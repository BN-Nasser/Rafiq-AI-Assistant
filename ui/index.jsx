import React, { useState, useEffect } from 'react';
import DataMenuCard from './flows/DataFlow/DataMenuCard';
import EDAFlow from './flows/DataFlow/EDAFlow/index';
import { COLORS } from './shared/tokens';

export default function FileIntelligenceSuite({ file, message }) {
  const [view, setView] = useState(null);
  const [action, setAction] = useState(null);
  
  const flowType = (file?.type === 'csv' || file?.type === 'excel') ? 'data' : 'doc';

  useEffect(() => {
    if (!message) {
      setView('menu');
      return;
    }

    const text = message.toLowerCase();
    
    if (text.includes('eda') || text.includes('analyze')) {
      setView('action');
      setAction('eda');
    } else if (text.includes('clean')) {
      setView('action');
      setAction('cleaning');
    } else if (text.includes('summary') || text.includes('summarize')) {
      setView('action');
      setAction('summary');
    } else if (text.includes('?') || text.includes('what') || text.includes('how')) {
      setView('none');
    } else {
      setView('menu');
    }
  }, [message]);

  if (view === 'none' || !file) return null;

  return (
    <div className="flex flex-col gap-4 my-6 items-start w-full max-w-[500px]">
      {view === 'menu' && flowType === 'data' && (
        <DataMenuCard 
          onAction={(a) => { setView('action'); setAction(a); }} 
          disabled={action !== null}
        />
      )}

      {view === 'action' && action === 'eda' && (
        <EDAFlow file={file} />
      )}
      
      {view === 'action' && action !== 'eda' && (
        <div className="w-full bg-white p-6 border border-[var(--borderFaint)] rounded-[16px] shadow-sm"
             style={{ '--borderFaint': COLORS.borderFaint }}>
           <p className="text-[13px] text-[var(--textSecondary)]" style={{ '--textSecondary': COLORS.textSecondary }}>
             Starting {action} flow for {file.name}...
           </p>
        </div>
      )}
      
      <div className="flex items-center gap-2 px-2">
        <div className={`w-1.5 h-1.5 rounded-full ${action ? 'bg-blue-500 animate-pulse' : 'bg-gray-300'}`} />
        <span className="text-[10px] font-bold text-[var(--textTertiary)] uppercase tracking-[0.2em]" style={{ '--textTertiary': COLORS.textTertiary }}>
          Intelligence Suite Active
        </span>
      </div>
    </div>
  );
}
