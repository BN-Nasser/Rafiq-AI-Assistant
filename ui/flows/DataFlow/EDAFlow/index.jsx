import React, { useState } from 'react';
import TargetSelector from './TargetSelector';
import QualityCheckCard from './QualityCheckCard';

export default function EDAFlow({ file }) {
  const [step, setStep] = useState('quality'); // Starting with quality check
  const [target, setTarget] = useState(null);
  const [isCleaned, setIsCleaned] = useState(false);

  const mockIssues = [
    { title: 'Missing Values Detected', desc: '3.2% of rows have null values in key columns.', severity: 'high' },
    { title: 'Outliers in Sales', desc: '12 data points found beyond 3 standard deviations.', severity: 'medium' }
  ];

  if (step === 'quality') {
    return (
      <QualityCheckCard 
        issues={mockIssues}
        onFix={() => {
          setIsCleaned(true);
          setStep(0);
        }}
        onSkip={() => setStep(0)}
      />
    );
  }

  if (step === 0) {
    return (
      <TargetSelector 
        columns={file?.columns || []} 
        onSelect={(col) => {
          setTarget(col);
          setStep(1);
        }} 
      />
    );
  }

  return (
    <div className="w-full bg-white p-6 border border-[#E5E7EB] rounded-[16px] shadow-sm">
      <div className="flex items-center gap-2 mb-4">
        <div className="w-2 h-2 rounded-full bg-green-500"></div>
        <span className="text-[12px] font-bold text-[#111827]">
          {isCleaned ? 'Preprocessed Data Ready' : 'Original Data Active'}
        </span>
      </div>
      <p className="text-[13px] text-gray-500">
        Analyzing <span className="font-mono font-bold text-[#111827]">{target}</span>...
      </p>
    </div>
  );
}
