import { Lock } from 'lucide-react';
import { useState, type FormEvent } from 'react';

interface AuthModalProps {
  open: boolean;
  error?: string | null;
  onSubmit: (token: string) => void;
}

export function AuthModal({ open, error, onSubmit }: AuthModalProps) {
  const [token, setToken] = useState('');

  if (!open) return null;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!token.trim()) return;
    onSubmit(token.trim());
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <form
        onSubmit={handleSubmit}
        className="w-full max-w-sm space-y-4 rounded-2xl border border-[#2A3746] bg-[#171F27] p-5 shadow-2xl"
      >
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-cyan-400/35 bg-cyan-500/15 text-cyan-300">
            <Lock className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-slate-100">ROVA Access Token</h2>
            <p className="text-xs text-slate-400">Enter token from server .env</p>
          </div>
        </div>

        <input
          type="password"
          value={token}
          onChange={(e) => setToken(e.target.value)}
          placeholder="ROVA_API_TOKEN"
          autoFocus
          className="h-11 w-full rounded-xl border border-[#2A3746] bg-[#0F1419] px-3 text-sm text-slate-100 placeholder:text-slate-500 focus:border-cyan-400 focus:outline-none"
        />

        {error && <p className="text-xs text-red-300">{error}</p>}

        <button
          type="submit"
          disabled={!token.trim()}
          className="h-11 w-full rounded-xl bg-cyan-500 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-40"
        >
          Unlock
        </button>
      </form>
    </div>
  );
}
