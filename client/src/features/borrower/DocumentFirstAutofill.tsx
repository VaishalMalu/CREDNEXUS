import React, { useState } from 'react';
import { IconCloudUpload, IconMicrophone, IconCheck, IconAlertTriangle, IconRefresh } from '@tabler/icons-react';
import { api } from '../../api';

export interface AutofillPayload {
  enterpriseName?: string;
  panNumber?: string;
  gstin?: string;
  udyamNumber?: string;
  registeredAddress?: string;
  ownerName?: string;
  ownerDob?: string;
  fatherSpouse?: string;
  gender?: string;
  mobile?: string;
  pincode?: string;
  district?: string;
  state?: string;
  aadhaarMasked?: string;
  sourceDoc: string;
}

interface Props {
  onApplyAutofill: (data: AutofillPayload) => void;
  onVoicePopulate: (targetField: string, value: string) => void;
}

const DOC_CATEGORIES = [
  {
    group: 'Applicant Identity',
    items: [
      { docType: 'PAN', label: 'PAN Card', required: true },
      { docType: 'AADHAAR', label: 'Aadhaar Card (Masked)', required: true },
    ],
  },
  {
    group: 'Business Registration',
    items: [
      { docType: 'GST_REGISTRATION', label: 'GST Registration Certificate', required: false },
      { docType: 'UDYAM_CERT', label: 'Udyam Registration Certificate', required: false },
    ],
  },
  {
    group: 'Financial Documents',
    items: [
      { docType: 'BANK_STATEMENT', label: 'Bank Statement (PDF)', required: true },
    ],
  },
];

export const DocumentFirstAutofill: React.FC<Props> = ({ onApplyAutofill, onVoicePopulate }) => {
  const [uploads, setUploads] = useState<Record<string, { status: string; fileName?: string; extraction?: any; error?: string }>>({});
  const [voiceField, setVoiceField] = useState('enterpriseName');
  const [voiceText, setVoiceText] = useState('');
  const [listening, setListening] = useState(false);
  const [voiceError, setVoiceError] = useState<string | null>(null);

  const handleFile = async (docType: string, file: File | null) => {
    if (!file) return;
    setUploads((prev) => ({ ...prev, [docType]: { status: 'PROCESSING', fileName: file.name } }));
    try {
      const res = await api.extractDocumentPreview(docType, file);
      const ext = res.extraction || {};
      setUploads((prev) => ({
        ...prev,
        [docType]: { status: ext.processing_status || 'COMPLETED', fileName: file.name, extraction: ext },
      }));

      const sd = ext.structured_data || {};
      const mapped: AutofillPayload = { sourceDoc: docType };
      if (sd.enterprise_name || sd.legal_name) mapped.enterpriseName = sd.enterprise_name || sd.legal_name;
      if (sd.pan_number) mapped.panNumber = sd.pan_number;
      else if (sd.pan_masked && !sd.pan_masked.includes('*')) mapped.panNumber = sd.pan_masked;
      if (sd.gstin) mapped.gstin = sd.gstin;
      if (sd.udyam_number) mapped.udyamNumber = sd.udyam_number;
      if (sd.principal_place_of_business || sd.address) mapped.registeredAddress = sd.principal_place_of_business || sd.address;
      if (sd.name) mapped.ownerName = sd.name;
      if (sd.date_of_birth_or_incorporation || sd.date_or_year_of_birth) {
        mapped.ownerDob = sd.date_of_birth_or_incorporation || sd.date_or_year_of_birth;
      }
      if (sd.father_name || sd.father_spouse) mapped.fatherSpouse = sd.father_name || sd.father_spouse;
      if (sd.gender) mapped.gender = sd.gender;
      if (sd.mobile) mapped.mobile = sd.mobile;
      if (sd.pincode) mapped.pincode = sd.pincode;
      if (sd.district) mapped.district = sd.district;
      if (sd.state) mapped.state = sd.state;
      if (sd.aadhaar_masked) mapped.aadhaarMasked = sd.aadhaar_masked;
      onApplyAutofill(mapped);
    } catch (err: any) {
      setUploads((prev) => ({
        ...prev,
        [docType]: { status: 'FAILED', fileName: file.name, error: err?.message || 'OCR processing failed' },
      }));
    }
  };

  const startVoice = () => {
    setVoiceError(null);
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      setVoiceError('Browser speech recognition is unavailable. Please type or use Chrome/Edge.');
      return;
    }
    const rec = new SpeechRec();
    rec.lang = 'en-IN';
    rec.interimResults = false;
    rec.onstart = () => setListening(true);
    rec.onend = () => setListening(false);
    rec.onerror = (e: any) => {
      setListening(false);
      setVoiceError(`Voice error: ${e.error}`);
    };
    rec.onresult = (e: any) => {
      const transcript = e.results?.[0]?.[0]?.transcript || '';
      setVoiceText(transcript);
    };
    rec.start();
  };

  return (
    <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-4 sm:p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Step 1 · Smart Document Upload & OCR Auto-Fill</h3>
          <p className="text-[11px] text-slate-500">
            Upload your KYC, business registration, or bank statement. Extracted details will auto-fill the form below for your review.
          </p>
        </div>
        <span className="rounded-full bg-violet-50 border border-violet-200 px-2.5 py-0.5 text-[11px] font-medium text-violet-700">
          Smart Auto-Fill
        </span>
      </div>

      <div className="grid gap-3 md:grid-cols-3">
        {DOC_CATEGORIES.map((cat) => (
          <div key={cat.group} className="rounded-lg border border-slate-200 bg-slate-50/60 p-3 space-y-2.5">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{cat.group}</div>
            {cat.items.map((item) => {
              const state = uploads[item.docType];
              return (
                <div key={item.docType} className="rounded-lg border border-slate-200 bg-white p-2.5 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium text-slate-800">{item.label}</span>
                    <span className={`text-[10px] font-medium px-1.5 py-0.5 rounded ${item.required ? 'bg-amber-50 text-amber-700' : 'bg-slate-100 text-slate-500'}`}>
                      {item.required ? 'Required' : 'Optional'}
                    </span>
                  </div>
                  <label className="flex cursor-pointer items-center justify-center gap-1.5 rounded-md border border-dashed border-slate-300 bg-slate-50 px-2 py-1.5 text-[11px] font-medium text-slate-600 hover:border-violet-400 hover:text-violet-700">
                    <IconCloudUpload size={14} />
                    <span>{state?.status === 'PROCESSING' ? 'Processing OCR...' : state?.fileName ? 'Replace file' : 'Upload PDF / Image'}</span>
                    <input
                      type="file"
                      accept=".pdf,.png,.jpg,.jpeg"
                      className="hidden"
                      onChange={(e) => handleFile(item.docType, e.target.files?.[0] || null)}
                    />
                  </label>
                  {state && (
                    <div className="flex items-center justify-between text-[10px]">
                      <span className="truncate text-slate-500 max-w-[130px]">{state.fileName}</span>
                      {state.status === 'FAILED' ? (
                        <span className="inline-flex items-center gap-1 text-rose-600 font-medium">
                          <IconAlertTriangle size={12} /> Failed
                        </span>
                      ) : state.status === 'PROCESSING' ? (
                        <span className="inline-flex items-center gap-1 text-violet-600 font-medium">
                          <IconRefresh size={12} className="animate-spin" /> Extracting
                        </span>
                      ) : state.extraction?.doc_type_match === false ? (
                        <span className="inline-flex shrink-0 whitespace-nowrap items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-amber-700 font-medium border border-amber-200">
                          <IconAlertTriangle size={11} /> Wrong doc
                        </span>
                      ) : (
                        <span className="inline-flex shrink-0 whitespace-nowrap items-center gap-1 text-emerald-700 font-medium">
                          <IconCheck size={12} /> {state.extraction?.detected_doc_type || state.status}
                        </span>
                      )}
                    </div>
                  )}
                  {state?.extraction?.doc_type_match === false && (
                    <div className="rounded-md bg-amber-50 border border-amber-200 px-2.5 py-1.5 text-[11px] leading-snug text-amber-800">
                      Detected <strong>{(state.extraction?.detected_doc_type || 'UNKNOWN').replace(/_/g, ' ')}</strong>. Please upload your <strong>{item.label}</strong>.
                    </div>
                  )}
                  {state?.error && <div className="text-[10px] text-rose-600">{state.error}</div>}
                </div>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
};
