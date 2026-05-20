import React from 'react';
import { COLORS } from './tokens';

export const StepIndicator = ({ current, total }) => (
  <div className="flex items-center justify-between mb-5">
    <div className="flex gap-1.5 items-center">
      {[...Array(total)].map((_, i) => (
        <div 
          key={i} 
          className={`h-1.5 rounded-full transition-all duration-300 ${i < current ? 'w-4 bg-[var(--greenText)]' : i === current ? 'w-6 bg-[var(--blueText)]' : 'w-1.5 bg-[var(--borderDefault)]'}`}
          style={{ 
            '--greenText': COLORS.greenText, 
            '--blueText': COLORS.blueText, 
            '--borderDefault': COLORS.borderDefault 
          }} 
        />
      ))}
    </div>
    <span className="text-[10px] font-bold text-[var(--textTertiary)] uppercase tracking-widest" style={{ '--textTertiary': COLORS.textTertiary }}>
      Step {current + 1} of {total}
    </span>
  </div>
);
