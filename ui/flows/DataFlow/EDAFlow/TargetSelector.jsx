import React from 'react';
import { StepIndicator } from '../../../shared/StepIndicator';
import { COLORS } from '../../../shared/tokens';

export default function TargetSelector({ columns, onSelect }) {
  if (!columns) return null;

  return (
    <div className="w-full bg-white p-5 border border-[var(--borderFaint)] rounded-[16px] shadow-sm animate-in fade-in slide-in-from-bottom-3 duration-300"
         style={{ '--borderFaint': COLORS.borderFaint }}>
      <StepIndicator current={0} total={3} />
      <h3 className="text-[15px] font-bold text-[var(--textPrimary)] mb-1" style={{ '--textPrimary': COLORS.textPrimary }}>Select Target Column</h3>
      <p className="text-[12px] text-[var(--textSecondary)] mb-6" style={{ '--textSecondary': COLORS.textSecondary }}>The variable you want to analyze or predict.</p>
      
      <div className="flex flex-wrap gap-2">
        {columns.map((col, idx) => (
          <button
            key={col.name}
            onClick={() => onSelect(col.name)}
            style={{ animationDelay: `${idx * 40}ms` }}
            className="flex items-center gap-2 px-4 py-2 bg-[var(--surfaceMuted)] border border-[var(--borderFaint)] rounded-full text-[12px] font-semibold text-[var(--textPrimary)] hover:bg-[var(--blueBg)] hover:border-[var(--blueBorder)] hover:text-[var(--blueText)] transition-all animate-in fade-in slide-in-from-left-2 group"
            style={{ 
              '--surfaceMuted': COLORS.surfaceMuted, 
              '--borderFaint': COLORS.borderFaint, 
              '--textPrimary': COLORS.textPrimary,
              '--blueBg': COLORS.blueBg,
              '--blueBorder': COLORS.blueBorder,
              '--blueText': COLORS.blueText
            }}
          >
            {col.name}
            <span className={`text-[9px] uppercase px-1.5 py-0.5 rounded font-bold ${col.type === 'numeric' ? 'bg-blue-100 text-blue-600' : 'bg-purple-100 text-purple-600'}`}>
              {col.type}
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}
