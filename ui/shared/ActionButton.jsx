import React from 'react';
import { COLORS, RADIUS } from './tokens';

export const ActionButton = ({ icon: Icon, title, desc, onClick, disabled, selected }) => (
  <button
    onClick={onClick}
    disabled={disabled}
    className={`flex flex-col items-start p-4 text-left transition-all duration-200 border group w-full
      ${disabled ? 'opacity-40 cursor-not-allowed' : 'hover:bg-[var(--surfaceMuted)] active:scale-[0.98]'}
      ${selected ? 'border-[var(--blueBorder)] bg-[var(--blueBg)] shadow-sm' : 'border-[var(--borderFaint)] bg-[var(--surface)]'}
    `}
    style={{ 
      borderRadius: RADIUS.md, 
      '--surfaceMuted': COLORS.surfaceMuted, 
      '--blueBorder': COLORS.blueBorder, 
      '--blueBg': COLORS.blueBg, 
      '--borderFaint': COLORS.borderFaint, 
      '--surface': COLORS.surface 
    }}
  >
    <div className={`mb-3 p-2.5 rounded-lg transition-transform group-hover:scale-105 ${selected ? 'bg-white text-[var(--blueText)] shadow-sm' : 'bg-[var(--surfaceMuted)] text-[var(--textSecondary)]'}`}
         style={{ '--blueText': COLORS.blueText, '--surfaceMuted': COLORS.surfaceMuted, '--textSecondary': COLORS.textSecondary }}>
      <Icon className="w-5 h-5" />
    </div>
    <span className="text-[13px] font-bold text-[var(--textPrimary)] mb-1 leading-tight" style={{ '--textPrimary': COLORS.textPrimary }}>{title}</span>
    <span className="text-[11px] text-[var(--textSecondary)] leading-snug" style={{ '--textSecondary': COLORS.textSecondary }}>{desc}</span>
  </button>
);
