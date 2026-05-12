import React from 'react';
import { ActionButton } from '../../shared/ActionButton';
import * as Icons from '../../shared/icons';
import { COLORS } from '../../shared/tokens';

export default function DataMenuCard({ onAction, disabled }) {
  return (
    <div className="w-full bg-white p-5 border border-[var(--borderFaint)] shadow-sm animate-in fade-in slide-in-from-bottom-2 duration-300"
         style={{ borderRadius: '14px', '--borderFaint': COLORS.borderFaint }}>
      <h2 className="text-[15px] font-bold text-[var(--textPrimary)] mb-5" style={{ '--textPrimary': COLORS.textPrimary }}>Intelligence Options</h2>
      <div className="grid grid-cols-2 gap-4">
        <ActionButton 
          icon={Icons.EDA} 
          title="EDA Analysis" 
          desc="Stats, distributions, correlations" 
          onClick={() => onAction('eda')}
          disabled={disabled}
        />
        <ActionButton 
          icon={Icons.ML} 
          title="Predictive Model" 
          desc="Build and train a model" 
          onClick={() => onAction('ml')}
          disabled={disabled}
        />
        <ActionButton 
          icon={Icons.Sparkle} 
          title="Data Cleaning" 
          desc="Fix issues and handle missing data" 
          onClick={() => onAction('cleaning')}
          disabled={disabled}
        />
        <ActionButton 
          icon={Icons.Shield} 
          title="Risk Analysis" 
          desc="Institutional risk assessment" 
          onClick={() => onAction('risk')}
          disabled={disabled}
        />
      </div>
    </div>
  );
}
