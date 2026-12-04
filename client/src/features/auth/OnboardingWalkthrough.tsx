import React, { useState } from 'react';
import { IconArrowRight, IconChevronRight } from '@tabler/icons-react';

interface Slide {
  id: string;
  tag: string;
  title: string;
  description: string;
  image: string;
  imageAlt: string;
}

const SLIDES: Slide[] = [
  {
    id: 'msme-credit',
    tag: 'For Indian MSMEs',
    title: 'Place for growing your MSME business',
    description:
      'Apply for Working Capital, Term Loans, or collateral-free CGTMSE credit with clear EMI estimates in minutes.',
    image: '/assets/msme-workshop.jpg',
    imageAlt: 'Indian MSME workshop owner reviewing business records',
  },
  {
    id: 'digital-kyc',
    tag: 'Cash-Flow & KYC',
    title: 'Verified GST, Bank & DigiLocker checks',
    description:
      'Upload statements or pull verified records via RBI Account Aggregator & DigiLocker, with Voice & Video KYC in EN, தமிழ், or हिन्दी.',
    image: '/assets/advisor-portrait.jpg',
    imageAlt: 'CredNexus MSME relationship advisor',
  },
  {
    id: 'human-desk',
    tag: 'Credit Officer Desk',
    title: 'Transparent appraisal, human-signed',
    description:
      'Deterministic DSCR, FOIR, and 33 lending policy checks prepare the Credit Appraisal Memo—every final decision is reviewed by a credit officer.',
    image: '/assets/credit-officer-desk.jpg',
    imageAlt: 'Bank credit officer underwriting desk',
  },
];

export const OnboardingWalkthrough: React.FC<{
  onComplete: () => void;
}> = ({ onComplete }) => {
  const [index, setIndex] = useState(0);
  const slide = SLIDES[index];
  const isLast = index === SLIDES.length - 1;

  const handleNext = () => {
    if (isLast) {
      onComplete();
    } else {
      setIndex((prev) => prev + 1);
    }
  };

  return (
    <div className="min-h-screen w-full bg-slate-50 flex items-center justify-center p-0 sm:p-6">
      <div className="w-full max-w-md min-h-screen sm:min-h-[660px] bg-white sm:rounded-3xl sm:border sm:border-slate-200 sm:shadow-sm flex flex-col justify-between px-7 py-7 sm:px-9 sm:py-9">
        {/* Top Brand Dot / Logo + Skip */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <img
              src="/assets/crednexus-mark.png"
              alt="CredNexus"
              className="h-9 w-9 rounded-xl object-contain p-0.5 bg-white border border-slate-100"
            />
            <span className="text-xs font-bold tracking-[0.12em] text-slate-900 uppercase">
              CredNexus
            </span>
          </div>
          <button
            type="button"
            onClick={onComplete}
            className="compact-chip text-xs font-medium text-slate-400 hover:text-slate-700 transition-colors cursor-pointer"
          >
            Skip
          </button>
        </div>

        {/* Center Circular Photo + Headline (animated on slide change) */}
        <div key={slide.id} className="my-auto py-6 flex flex-col items-center text-center space-y-7">
          <div className="relative flex items-center justify-center animate-cn-scale-in">
            {/* Animated Brand Indigo Halo */}
            <div
              aria-hidden="true"
              className="h-56 w-56 sm:h-60 sm:w-60 rounded-full animate-cn-halo"
              style={{
                background: 'linear-gradient(145deg, #3b2878 0%, #4c1d95 65%, #06b6d4 100%)',
              }}
            />
            <img
              src={slide.image}
              alt={slide.imageAlt}
              className="absolute h-52 w-52 sm:h-56 sm:w-56 rounded-full object-cover border-4 border-white shadow-md transition-transform duration-300"
            />
          </div>

          <div className="space-y-3 max-w-xs animate-cn-slide-up">
            <span className="inline-block rounded-full bg-[#3b2878]/10 px-3 py-1 text-[11px] font-semibold text-[#3b2878]">
              {slide.tag}
            </span>
            <h1 className="text-2xl sm:text-[26px] font-bold tracking-tight text-slate-900 leading-tight">
              {slide.title}
            </h1>
            <p className="text-xs sm:text-sm text-slate-500 leading-relaxed">
              {slide.description}
            </p>
          </div>
        </div>

        {/* Bottom Progress Dots + Signature Rounded Square Next Button */}
        <div className="flex items-center justify-between pt-2">
          <div className="flex items-center gap-1.5" role="tablist" aria-label="Onboarding slides">
            {SLIDES.map((s, i) => (
              <button
                key={s.id}
                type="button"
                aria-label={`Slide ${i + 1}`}
                onClick={() => setIndex(i)}
                className={`compact-chip h-2 rounded-full transition-all duration-200 cursor-pointer ${
                  i === index ? 'w-6 bg-[#3b2878]' : 'w-2 bg-slate-200 hover:bg-slate-300'
                }`}
              />
            ))}
          </div>

          <button
            type="button"
            onClick={handleNext}
            aria-label={isLast ? 'Get Started' : 'Next slide'}
            className="inline-flex items-center justify-center gap-2 rounded-2xl bg-[#3b2878] text-white h-12 px-4 min-w-[48px] font-semibold text-xs hover:bg-[#4c1d95] active:scale-95 transition-all duration-150 shadow-sm cursor-pointer"
          >
            {isLast ? (
              <>
                <span>Get Started</span>
                <IconArrowRight className="h-4 w-4" stroke={2.25} />
              </>
            ) : (
              <IconChevronRight className="h-5 w-5" stroke={2.25} />
            )}
          </button>
        </div>
      </div>
    </div>
  );
};
