import React from 'react';
import { COLORS } from '../../../shared/tokens';
import * as Icons from '../../../shared/icons';

export default function QualityCheckCard({ issues, onFix, onSkip }) {
  const hasCriticalIssues = issues.some(i => i.severity === 'high');

  return (
    <div className="w-full bg-white p-6 border border-[var(--borderFaint)] rounded-[16px] shadow-sm animate-in fade-in zoom-in-95 duration-300"
         style={{ '--borderFaint': COLORS.borderFaint }}>
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <div className={`p-2 rounded-lg ${hasCriticalIssues ? 'bg-red-100 text-red-600' : 'bg-amber-100 text-amber-600'}`}>
            <Icons.Warning className="w-5 h-5" />
          </div>
          <div>
            <h3 className="text-[15px] font-bold text-[var(--textPrimary)]" style={{ '--textPrimary': COLORS.textPrimary }}>Data Quality Audit</h3>
            <p className="text-[11px] text-[var(--textSecondary)]" style={{ '--textSecondary': COLORS.textSecondary }}>Checking integrity before analysis</p>
          </div>
        </div>
        <span className={`px-2 py-1 rounded text-[10px] font-bold uppercase ${hasCriticalIssues ? 'bg-red-50 text-red-600 border border-red-100' : 'bg-amber-50 text-amber-600 border border-amber-100'}`}>
          {issues.length} Issues Found
        </span>
      </div>

      <div className="space-y-3 mb-8">
        {issues.map((issue, idx) => (
          <div key={idx} className="flex items-start gap-3 p-3 bg-[var(--surfaceMuted)] rounded-xl border border-[var(--borderFaint)]"
               style={{ '--surfaceMuted': COLORS.surfaceMuted, '--borderFaint': COLORS.borderFaint }}>
            <div className={`mt-0.5 w-1.5 h-1.5 rounded-full ${issue.severity === 'high' ? 'bg-red-500 shadow-[0_0_8px_rgba(239,68,68,0.5)]' : 'bg-amber-500'}`} />
            <div className="flex-1">
              <p className="text-[12px] font-semibold text-[var(--textPrimary)]" style={{ '--textPrimary': COLORS.textPrimary }}>{issue.title}</p>
              <p className="text-[11px] text-[var(--textSecondary)] leading-relaxed" style={{ '--textSecondary': COLORS.textSecondary }}>{issue.desc}</p>
            </div>
          </div>
        ))}
      </div>

      <div className="flex gap-3">
        <button 
          onClick={onFix}
          className="flex-1 flex items-center justify-center gap-2 py-3 bg-[var(--textPrimary)] text-white rounded-xl text-[12px] font-bold hover:bg-black transition-all shadow-md active:scale-[0.98]"
          style={{ '--textPrimary': COLORS.textPrimary }}
        >
          <Icons.Sparkle className="w-4 h-4" />
          Clean & Preprocess Data
        </button>
        <button 
          onClick={onSkip}
          className="px-6 py-3 border border-[var(--borderDefault)] text-[var(--textSecondary)] rounded-xl text-[12px] font-bold hover:bg-gray-50 transition-all"
          style={{ '--borderDefault': COLORS.borderDefault, '--textSecondary': COLORS.textSecondary }}
        >
          Skip to Analysis
        </button>
      </div>
    </div>
  );
}
