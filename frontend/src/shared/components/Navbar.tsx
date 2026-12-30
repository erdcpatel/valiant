import React, { useState, useEffect, useRef } from 'react';
import { PlayCircle, History, Layers, Terminal, User, ShieldCheck, Clock, KeyRound, SlidersHorizontal, MoreHorizontal, Download } from 'lucide-react';
import { UserProfile, EnvironmentInfo } from '../../types';
import { EnvironmentSelector } from './EnvironmentSelector';

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed'; platform: string }>;
}

interface NavbarProps {
  currentTab: 'workflows' | 'live' | 'history' | 'automation';
  onSelectTab: (tab: 'workflows' | 'live' | 'history' | 'automation') => void;
  activeRunId?: string | null;
  currentUser: UserProfile | null;
  onOpenAuth: () => void;
  onOpenCredentials: () => void;
  onOpenConfig: () => void;
  environments: EnvironmentInfo[];
  activeEnvironment: string;
  onSelectEnvironment: (env: string) => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  currentTab,
  onSelectTab,
  activeRunId,
  currentUser,
  onOpenAuth,
  onOpenCredentials,
  onOpenConfig,
  environments,
  activeEnvironment,
  onSelectEnvironment,
}) => {
  const [moreOpen, setMoreOpen] = useState(false);
  const [installPrompt, setInstallPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const moreRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const isStandalone =
      typeof window !== 'undefined' &&
      (window.matchMedia?.('(display-mode: standalone)').matches ||
        (window.navigator as Navigator & { standalone?: boolean }).standalone === true);
    if (isStandalone) return;

    const handleBeforeInstall = (e: Event) => {
      e.preventDefault();
      setInstallPrompt(e as BeforeInstallPromptEvent);
    };
    const handleInstalled = () => setInstallPrompt(null);

    window.addEventListener('beforeinstallprompt', handleBeforeInstall);
    window.addEventListener('appinstalled', handleInstalled);
    return () => {
      window.removeEventListener('beforeinstallprompt', handleBeforeInstall);
      window.removeEventListener('appinstalled', handleInstalled);
    };
  }, []);

  const handleInstallApp = async () => {
    if (!installPrompt) return;
    await installPrompt.prompt();
    const { outcome } = await installPrompt.userChoice;
    if (outcome === 'accepted') {
      setInstallPrompt(null);
    }
  };

  useEffect(() => {
    if (!moreOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMoreOpen(false);
    };
    const onClickOutside = (e: MouseEvent) => {
      if (moreRef.current && !moreRef.current.contains(e.target as Node)) {
        setMoreOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    document.addEventListener('mousedown', onClickOutside);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      document.removeEventListener('mousedown', onClickOutside);
    };
  }, [moreOpen]);
  return (
    <header className="sticky top-0 z-40 w-full border-b border-slate-800 bg-slate-950/80 backdrop-blur-md">
      <div className="max-w-[1720px] mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-3">
        {/* Brand */}
        <button
          type="button"
          className="flex items-center space-x-3 shrink-0 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 rounded-xl"
          onClick={() => onSelectTab('workflows')}
        >
          <img
            src="/favicon.svg"
            alt="ValiantFlow"
            className="h-9 w-9 rounded-xl shadow-lg shadow-sky-500/15 shrink-0"
          />
          <div className="hidden lg:flex items-center whitespace-nowrap">
            <span className="text-xl font-bold tracking-tight bg-gradient-to-r from-white via-slate-200 to-sky-400 bg-clip-text text-transparent">
              VALIANTFLOW
            </span>
            <span className="hidden 2xl:inline-flex ml-2 px-2 py-0.5 text-[10px] font-semibold tracking-wide uppercase bg-sky-500/10 text-sky-400 border border-sky-500/20 rounded-full whitespace-nowrap">
              v0.1.1 Beta
            </span>
          </div>
        </button>

        {/* Navigation Tabs */}
        <nav className="flex items-center space-x-1 shrink-0">
          <button
            type="button"
            onClick={() => onSelectTab('workflows')}
            className={`flex items-center space-x-1.5 px-2 lg:px-3 py-2 rounded-lg text-xs lg:text-sm font-medium transition-all whitespace-nowrap ${
              currentTab === 'workflows'
                ? 'bg-sky-500/10 text-sky-400 border border-sky-500/30 shadow-sm'
                : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900'
            }`}
          >
            <Layers className="h-4 w-4 shrink-0" />
            <span>Workflows</span>
          </button>

          {activeRunId && (
            <button
              type="button"
              onClick={() => onSelectTab('live')}
              className={`relative flex items-center space-x-1.5 px-2 lg:px-3 py-2 rounded-lg text-xs lg:text-sm font-medium transition-all whitespace-nowrap ${
                currentTab === 'live'
                  ? 'bg-sky-500/10 text-sky-400 border border-sky-500/30'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900'
              }`}
            >
              <span className="relative flex h-2 w-2 shrink-0">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-sky-400 opacity-75"></span>
                <span className="relative inline-flex rounded-full h-2 w-2 bg-sky-500"></span>
              </span>
              <PlayCircle className="h-4 w-4 shrink-0" />
              <span>Live Run</span>
            </button>
          )}

          <button
            type="button"
            onClick={() => onSelectTab('history')}
            className={`flex items-center space-x-1.5 px-2 lg:px-3 py-2 rounded-lg text-xs lg:text-sm font-medium transition-all whitespace-nowrap ${
              currentTab === 'history'
                ? 'bg-sky-500/10 text-sky-400 border border-sky-500/30 shadow-sm'
                : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900'
            }`}
          >
            <History className="h-4 w-4 shrink-0" />
            <span>Run History</span>
          </button>

          <button
            type="button"
            onClick={() => onSelectTab('automation')}
            className={`flex items-center space-x-1.5 px-2 lg:px-3 py-2 rounded-lg text-xs lg:text-sm font-medium transition-all whitespace-nowrap ${
              currentTab === 'automation'
                ? 'bg-sky-500/10 text-sky-400 border border-sky-500/30 shadow-sm'
                : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900'
            }`}
          >
            <Clock className="h-4 w-4 shrink-0" />
            <span>Automation</span>
          </button>
        </nav>

        {/* Status & User Profile Trigger */}
        <div className="flex items-center space-x-2 shrink-0">
          {/* Environment Selector Dropdown */}
          <EnvironmentSelector
            environments={environments}
            activeEnvironment={activeEnvironment}
            onSelectEnvironment={onSelectEnvironment}
          />

          <button
            type="button"
            onClick={onOpenConfig}
            title="Shared Workflow Config"
            className="hidden lg:flex items-center space-x-1.5 px-2.5 2xl:px-3 py-1.5 text-xs font-medium text-slate-300 bg-slate-900 hover:bg-slate-800 border border-slate-800 rounded-lg transition-colors whitespace-nowrap"
          >
            <SlidersHorizontal className="h-3.5 w-3.5 shrink-0 text-indigo-400" />
            <span className="hidden 2xl:inline">Config</span>
          </button>

          <button
            type="button"
            onClick={onOpenCredentials}
            title="OS Credential Store"
            className="hidden lg:flex items-center space-x-1.5 px-2.5 2xl:px-3 py-1.5 text-xs font-medium text-slate-300 bg-slate-900 hover:bg-slate-800 border border-slate-800 rounded-lg transition-colors whitespace-nowrap"
          >
            <KeyRound className="h-3.5 w-3.5 shrink-0 text-sky-400" />
            <span className="hidden 2xl:inline">Credentials</span>
          </button>

          <a
            href="/docs"
            target="_blank"
            rel="noreferrer"
            title="API Docs (Swagger)"
            className="hidden lg:flex items-center space-x-1.5 px-2.5 2xl:px-3 py-1.5 text-xs font-mono font-medium text-slate-400 bg-slate-900 hover:bg-slate-800 border border-slate-800 rounded-lg transition-colors whitespace-nowrap"
          >
            <Terminal className="h-3.5 w-3.5 shrink-0" />
            <span className="hidden 2xl:inline">API Docs</span>
          </a>

          {installPrompt && (
            <button
              type="button"
              onClick={handleInstallApp}
              title="Install ValiantFlow as Desktop App"
              className="hidden lg:flex items-center space-x-1.5 px-2.5 2xl:px-3 py-1.5 text-xs font-medium text-sky-300 bg-sky-500/10 hover:bg-sky-500/20 border border-sky-500/30 rounded-lg transition-colors whitespace-nowrap"
            >
              <Download className="h-3.5 w-3.5 shrink-0" />
              <span className="hidden 2xl:inline">Install App</span>
            </button>
          )}

          {/* Compact Overflow Menu for < lg viewports */}
          <div ref={moreRef} className="relative lg:hidden">
            <button
              type="button"
              onClick={() => setMoreOpen((prev) => !prev)}
              aria-label="More tools"
              className="flex items-center p-1.5 rounded-lg text-slate-300 bg-slate-900 hover:bg-slate-800 border border-slate-800"
            >
              <MoreHorizontal className="h-4 w-4" />
            </button>
            {moreOpen && (
              <div
                onClick={() => setMoreOpen(false)}
                className="absolute right-0 mt-1.5 w-44 rounded-xl bg-slate-900 border border-slate-700 shadow-2xl py-1 z-50 text-xs"
              >
                <button
                  type="button"
                  onClick={onOpenConfig}
                  className="w-full px-3 py-2 text-left flex items-center space-x-2 text-slate-200 hover:bg-slate-800"
                >
                  <SlidersHorizontal className="h-3.5 w-3.5 text-indigo-400" />
                  <span>Shared Config</span>
                </button>
                <button
                  type="button"
                  onClick={onOpenCredentials}
                  className="w-full px-3 py-2 text-left flex items-center space-x-2 text-slate-200 hover:bg-slate-800"
                >
                  <KeyRound className="h-3.5 w-3.5 text-sky-400" />
                  <span>OS Credentials</span>
                </button>
                <a
                  href="/docs"
                  target="_blank"
                  rel="noreferrer"
                  className="w-full px-3 py-2 flex items-center space-x-2 text-slate-200 hover:bg-slate-800"
                >
                  <Terminal className="h-3.5 w-3.5 text-slate-400" />
                  <span>API Docs</span>
                </a>
                {installPrompt && (
                  <button
                    type="button"
                    onClick={handleInstallApp}
                    className="w-full px-3 py-2 text-left flex items-center space-x-2 text-sky-300 hover:bg-slate-800 border-t border-slate-800 mt-1 pt-2"
                  >
                    <Download className="h-3.5 w-3.5 text-sky-400" />
                    <span>Install App</span>
                  </button>
                )}
              </div>
            )}
          </div>

          {/* User Sign-In Button / Active Badge */}
          <button
            type="button"
            onClick={onOpenAuth}
            className={`inline-flex items-center space-x-2 px-2.5 xl:px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors whitespace-nowrap ${
              currentUser?.authenticated
                ? 'bg-emerald-950/60 border-emerald-800/80 text-emerald-300 hover:bg-emerald-900/50'
                : 'bg-slate-900 border-slate-800 text-slate-300 hover:text-white hover:bg-slate-800'
            }`}
          >
            {currentUser?.authenticated ? (
              <>
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
                <span className="font-semibold">{currentUser.username}</span>
                <span className="text-[10px] uppercase font-bold text-emerald-400/80">({currentUser.role})</span>
              </>
            ) : (
              <>
                <User className="h-3.5 w-3.5 text-slate-400" />
                <span><span className="hidden xl:inline">Operator </span>Sign In</span>
              </>
            )}
          </button>
        </div>
      </div>
    </header>
  );
};
