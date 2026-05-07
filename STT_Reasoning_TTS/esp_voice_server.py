import asyncio
import serial
import struct
import os
import math
from dotenv import load_dotenv
from openai import AsyncOpenAI

from deepgram import (
    DeepgramClient,
    DeepgramClientOptions,
    LiveTranscriptionEvents,
    LiveOptions,
)

load_dotenv()

# CONFIGURATION
SERIAL_PORT = os.getenv("SERIAL_PORT", "COM3")
BAUD_RATE = int(os.getenv("BAUD_RATE", "921600")) # Matching new ESP32 speed
DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY", "your_deepgram_api_key_here")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "your_openai_api_key_here")

llm_client = AsyncOpenAI(api_key=OPENAI_API_KEY)
transcript_queue = asyncio.Queue()

from deepgram import SpeakOptions

async def process_with_gpt(text, deepgram_client, dg_connection, ser):
    if not text.strip(): return
    print(f"\n🤔 Thinking... [Input: {text}]")
    try:
        # 1. Get Text from GPT
        completion = await llm_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a helpful witty AI voice assistant. Keep answers brief (max 2 sentences)."},
                {"role": "user", "content": text}
            ]
        )
        ai_text = completion.choices[0].message.content
        print(f"🤖 AI: {ai_text}")

        # 2. Get Audio from Deepgram TTS
        print("🔊 Generating Audio...")
        options = SpeakOptions(
            model="aura-asteria-en",
            encoding="linear16",
            sample_rate=16000
        )
        
        # Using the `deepgram_client` passed from main
        # CORRECTED: .speak.v("1")
        res = deepgram_client.speak.v("1").stream(
            {"text": ai_text}, 
            options
        )
        
        # 3. Stream Audio to ESP32
        
        # Clear input buffer to avoid hearing ourselves (simple echo cancellation)
        ser.reset_input_buffer()
        
        print("▶️ Playing... ", end="", flush=True)
        
        audio_data = res.stream.read() # Read all at once for simplicity first, or chunk it.
        
        # Chunking 1024 bytes at a time
        CHUNK_SIZE = 1024
        
        # Silence chunk to keep Deepgram alive (320 bytes = 10ms of 16kHz mono 16-bit)
        silence_chunk = b'\x00' * 320 
        
        for i in range(0, len(audio_data), CHUNK_SIZE):
            chunk = audio_data[i:i+CHUNK_SIZE]
            
            # Apply Digital Gain to TTS (2x Louder)
            # Unpack, Multiply, Clamp, Repack
            if len(chunk) % 2 == 0:
                count = len(chunk) // 2
                shorts = struct.unpack(f'<{count}h', chunk)
                amplified = []
                for s in shorts:
                    val = int(s * 2.0) # 2x Gain
                    val = max(-32768, min(32767, val))
                    amplified.append(val)
                chunk = struct.pack(f'<{len(amplified)}h', *amplified)
            
            ser.write(chunk)
            
            # Keep Deepgram Connection Alive by sending silence
            # We don't want to flood it, just every few chunks
            if i % (CHUNK_SIZE * 5) == 0: 
                 dg_connection.send(silence_chunk)
            
            # Pace transmission:
            # Chunk (1024 bytes) = 32ms audio.
            # Tx time @ 921k ~ 11ms.
            # Sleep 0.015s (15ms) -> Total cycle ~26ms.
            # This is slightly faster than real-time (32ms) to keep buffer full.
            # Prevents "Cracky" underrun audio.
            await asyncio.sleep(0.015)
            
        print("Done.")

    except Exception as e:
        print(f"✗ Error: {e}")


async def main():
    try:
        loop = asyncio.get_running_loop()
        try:
            ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
            print("✓ Serial Connected")
        except Exception as e:
            print(f"⚠️ Serial Error: {e}\nIs the Arduino Serial Monitor open? Close it.")
            return

        print("☁️ Connecting to Deepgram...")
        deepgram = DeepgramClient(DEEPGRAM_API_KEY, DeepgramClientOptions(verbose=False))
        dg_connection = deepgram.listen.live.v("1")

        # Buffer to hold speech segments until "over and out" is said
        transcript_buffer = []

        def on_message(self, result, **kwargs):
            transcript = result.channel.alternatives[0].transcript
            if len(transcript) > 0:
                if result.is_final:
                    # Append new Sentence to buffer
                    transcript_buffer.append(transcript)
                    
                    # Check full buffer for trigger phrase
                    full_text = " ".join(transcript_buffer).strip()
                    print(f"📝 Buffered: {full_text} ...")
                    
                    # Normalization for check
                    check_text = full_text.lower().replace(".", "").replace("!", "").replace("?", "")
                    
                    if "over and out" in check_text:
                        print("🚀 Trigger Detected! Sending to AI...")
                        
                        # Remove the trigger phrase from the actual query
                        final_query = full_text.replace("over and out", "").replace("Over and out", "").replace("Over and Out", "").strip()
                        
                        if final_query:
                            asyncio.run_coroutine_threadsafe(transcript_queue.put(final_query), loop)
                        else:
                            print("⚠️ Trigger only, no content.")
                            
                        transcript_buffer.clear()
                        
                else:
                    print(f"EAR: {transcript}", end='\r')

        dg_connection.on(LiveTranscriptionEvents.Transcript, on_message)
        dg_connection.on(LiveTranscriptionEvents.Error, lambda self, x, **kwargs: print(f"✗ DG Error: {x}"))

        options = LiveOptions(
            model="nova-2", 
            language="multi", 
            smart_format=True, 
            encoding="linear16", 
            channels=1, 
            sample_rate=16000, 
            interim_results=True,
            endpointing=300
        )

        if not dg_connection.start(options):
            print("Failed to start Deepgram connection")
            return

        print("✓ Deepgram Ready")
        print("🎤 Speak into the Mic! (Say 'Order and Out' to finish)")

        try:
            while True:
                # 1. READ AUDIO FROM MIC (Serial -> Deepgram)
                # Only read if there is data (non-blocking style)
                if ser.in_waiting > 0:
                    raw_data = ser.read(2048) 
                    
                    # Align to 2 bytes (16-bit)
                    if len(raw_data) % 2 != 0: 
                        raw_data += ser.read(1)
                    
                    count = len(raw_data) // 2
                    int16_samples = struct.unpack(f'<{count}h', raw_data)
                    
                    # DEBUG: Print RMS of every chunk
                    if len(int16_samples) > 0:
                        rms = math.sqrt(sum(s*s for s in int16_samples) / len(int16_samples))
                        print(f"DEBUG: Read {len(raw_data)} bytes | RMS: {int(rms)}", end='\r')

                    
                    # Apply Gain (15x)
                    GAIN_FACTOR = 30.0 # Increased from 15.0
                    amplified_samples = []
                    for s in int16_samples:
                        val = int(s * GAIN_FACTOR)
                        val = max(-32768, min(32767, val)) # Clamp
                        amplified_samples.append(val)
                    
                    # Repack to bytes
                    amplified_data = struct.pack(f'<{len(amplified_samples)}h', *amplified_samples)

                    # Send amplified data to Deepgram
                    dg_connection.send(amplified_data)
                
                # 2. PROCESS AI RESPONSES
                while not transcript_queue.empty():
                    text = await transcript_queue.get()
                    # PAUSE LISTENING (Implicitly handled by Serial flow, but good to note)
                    await process_with_gpt(text, deepgram, dg_connection, ser)
                    # RESUME LISTENING
                    
                await asyncio.sleep(0.001)

        except KeyboardInterrupt:
            print("\nStopping...")
        finally:
            dg_connection.finish()
            ser.close()

    except Exception as e:
        print(f"\nCRITICAL: {e}")

if __name__ == "__main__":
    asyncio.run(main())
