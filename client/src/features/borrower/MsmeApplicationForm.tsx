import React, { useState } from 'react';
import { IconFileCheck, IconPlus, IconTrash } from '@tabler/icons-react';
import { DocumentFirstAutofill, type AutofillPayload } from './DocumentFirstAutofill';
import {
  ALL_STATES,
  findLocationByCity,
  findLocationByDistrict,
  getCitiesForSelection,
  getDistrictsForState,
} from './indiaLocations';

type Row = Record<string, string>;
type Values = Record<string, any>;

const initialValues: Values = {
  header: { requestedAmount: '' },
  section_01: { enterpriseName: '' },
  section_02: {
    registeredAddress: '', registeredCity: '', registeredDistrict: '', registeredState: '', registeredPin: '',
    registeredEmail: '', registeredMobile: '', registeredTelephone: '',
    factoryAddress: '', factoryCity: '', factoryDistrict: '', factoryState: '', factoryPin: '',
    factoryEmail: '', factoryMobile: '', factoryTelephone: '',
  },
  section_03: { premisesStatus: '' },
  section_04: { panNumber: '' },
  section_05: { passportAvailable: '', passportNumber: '' },
  section_06: { kycNumber: '', idProofType: '', idProofNumber: '', addressProofType: '', addressProofNumber: '' },
  section_07: { constitution: '' },
  section_08: { gender: '' },
  section_09: { gstRegistered: '', gstin: '' },
  section_10: { tradeLicenseNumber: '' },
  section_11: { udyamNumber: '' },
  section_12: { udyamAssistNumber: '' },
  section_13: { eximCode: '' },
  section_14: { msmeClassification: '' },
  section_15: { establishmentDate: '' },
  section_16: { existingActivity: '', activitySince: '', proposedActivity: '', isNewUnit: false },
  section_17: { branch: '', city: '', district: '', state: '' },
  section_18: { zedRated: '', zedGrade: '' },
  section_19: { relationshipWithBankOfficial: '', relationshipDetails: '' },
  section_20: { owners: [{ name: '', dateOfBirth: '', fatherSpouse: '', qualification: '', since: '', shareholding: '', category: '', mobile: '', pan: '', residentialAddress: '', aadhaarOrDin: '', telephone: '', experienceYears: '' }] as Row[] },
  section_21: { associateConcerns: [] as Row[] },
  section_22: {
    existingCustomer: '', existingBank: '', existingBankSince: '', otherBankBranch: '', otherBankSince: '', loanPurpose: '',
  },
};

const fieldClass = 'h-[35px] w-full min-w-0 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-[13px] text-slate-800 placeholder:text-slate-400 outline-none transition focus:border-violet-400 focus:ring-2 focus:ring-violet-100';
const labelClass = 'mb-1 block text-[11px] font-medium leading-4 text-slate-700';

function Field({ label, children, note, error, required = false, className = '', labelClassName = '' }: { label: string; children: React.ReactNode; note?: string; error?: string; required?: boolean; className?: string; labelClassName?: string }) {
  return <label className={`block min-w-0 ${className}`}><span className={`${labelClass} ${labelClassName}`}>{label}{required && <span className="ml-1 text-rose-500">*</span>}</span>{children}{error && <span className="mt-1 block text-[11px] leading-4 text-rose-600">{error}</span>}{!error && note && <span className="mt-1 block text-[11px] leading-4 text-slate-400">{note}</span>}</label>;
}

function TextField({ label, value, onChange, required = false, type = 'text', placeholder, note, error, className = '', labelClassName = '', min, max, step, maxLength }: {
  label: string; value: string | number | undefined; onChange: (value: string) => void; required?: boolean; type?: string; placeholder?: string; note?: string; error?: string; className?: string; labelClassName?: string; min?: number; max?: number; step?: number; maxLength?: number;
}) {
  const inputClass = error
    ? `${fieldClass} border-rose-400 focus:border-rose-500 focus:ring-rose-100`
    : fieldClass;
  return <Field label={label} required={required} note={note} error={error} className={className} labelClassName={labelClassName}><input className={inputClass} type={type} value={value ?? ''} onChange={(event) => onChange(event.target.value)} required={required} placeholder={placeholder} min={min} max={max} step={step} maxLength={maxLength} /></Field>;
}

function SelectField({ label, value, onChange, options, required = false, note, className = '' }: {
  label: string; value: string; onChange: (value: string) => void; options: string[]; required?: boolean; note?: string; className?: string;
}) {
  return <Field label={label} required={required} note={note} className={className}><select className={fieldClass} value={value} onChange={(event) => onChange(event.target.value)} required={required}><option value="">Select…</option>{options.map((item) => <option key={item}>{item}</option>)}</select></Field>;
}

function LocationSelectFields({ city, district, state, onChange, required = false }: {
  city: string;
  district: string;
  state: string;
  onChange: (patch: { city?: string; district?: string; state?: string }) => void;
  required?: boolean;
}) {
  const districtOptions = getDistrictsForState(state);
  const cityOptions = getCitiesForSelection(state, district);

  const handleCityChange = (nextCity: string) => {
    if (!nextCity) {
      onChange({ city: '' });
      return;
    }
    const match = findLocationByCity(nextCity, state, district);
    if (match) {
      onChange({ city: match.city, district: match.district, state: match.state });
    } else {
      onChange({ city: nextCity });
    }
  };

  const handleDistrictChange = (nextDistrict: string) => {
    if (!nextDistrict) {
      onChange({ district: '', city: '' });
      return;
    }
    const match = findLocationByDistrict(nextDistrict);
    const nextState = match?.state || state;
    const validCities = getCitiesForSelection(nextState, nextDistrict);
    onChange({
      state: nextState,
      district: nextDistrict,
      city: validCities.includes(city) ? city : '',
    });
  };

  const handleStateChange = (nextState: string) => {
    if (!nextState) {
      onChange({ state: '', district: '', city: '' });
      return;
    }
    const validDistricts = getDistrictsForState(nextState);
    const nextDistrict = validDistricts.includes(district) ? district : '';
    const validCities = getCitiesForSelection(nextState, nextDistrict);
    onChange({
      state: nextState,
      district: nextDistrict,
      city: validCities.includes(city) ? city : '',
    });
  };

  return <>
    <SelectField label="City" value={city} onChange={handleCityChange} options={cityOptions} required={required} />
    <SelectField label="District" value={district} onChange={handleDistrictChange} options={districtOptions} required={required} />
    <SelectField label="State" value={state} onChange={handleStateChange} options={ALL_STATES} required={required} />
  </>;
}

function NumberedSection({ title, description, children, className = '' }: { number: number; title: string; description?: string; children: React.ReactNode; className?: string }) {
  return <section className={`h-full min-w-0 rounded-lg border border-slate-200 bg-white p-3 sm:p-4 ${className}`}>
    <div className="mb-3 min-h-[2.25rem]">
      <h3 className="text-[13px] font-semibold leading-5 text-slate-900">{title}</h3>{description && <p className="mt-0.5 text-[11px] leading-4 text-slate-500">{description}</p>}
    </div>
    {children}
  </section>;
}

function RepeatableRows({ title, rows, columns, onChange, addLabel = 'Add row', required = false }: {
  title: string; rows: Row[]; columns: { key: string; label: string; type?: string; options?: string[]; required?: boolean; min?: number; max?: number; step?: number }[]; onChange: (rows: Row[]) => void; addLabel?: string; required?: boolean;
}) {
  const setCell = (index: number, key: string, value: string) => onChange(rows.map((row, i) => i === index ? { ...row, [key]: value } : row));
  return <div className="space-y-3">
    <div className="flex items-center justify-between gap-3"><div className="text-xs font-semibold text-slate-700">{title}{required && <span className="ml-1 text-rose-500">*</span>}</div><button type="button" onClick={() => onChange([...rows, Object.fromEntries(columns.map((c) => [c.key, '']))])} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"><IconPlus size={14} />{addLabel}</button></div>
    {rows.length === 0 && <div className="rounded-lg border border-dashed border-slate-200 px-3 py-4 text-center text-xs text-slate-400">No entries added</div>}
    {rows.map((row, index) => <div key={index} className="rounded-xl border border-slate-200 bg-slate-50/60 p-3">
      <div className="mb-2 flex items-center justify-between"><span className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Entry {index + 1}</span>{rows.length > (required ? 1 : 0) && <button type="button" onClick={() => onChange(rows.filter((_, i) => i !== index))} aria-label={`Remove entry ${index + 1}`} className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"><IconTrash size={14} /></button>}</div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">{columns.map((column) => <Field key={column.key} label={column.label} required={column.required && index === 0}>
        {column.options ? <select className={fieldClass} value={row[column.key] ?? ''} onChange={(event) => setCell(index, column.key, event.target.value)} required={column.required && index === 0}><option value="">Select…</option>{column.options.map((option) => <option key={option}>{option}</option>)}</select> : <input className={fieldClass} type={column.type || 'text'} value={row[column.key] ?? ''} onChange={(event) => setCell(index, column.key, event.target.value)} required={column.required && index === 0} min={column.min} max={column.max} step={column.step} />}
      </Field>)}</div>
    </div>)}
  </div>;
}

export type MsmeApplicationSubmission = {
  business_name: string;
  constitution: string;
  owner_name: string;
  sector: string;
  state: string;
  district: string;
  vintage_years: number;
  annual_turnover_ttm_inr: null;
  product_code: string;
  requested_amount_inr: number;
  requested_tenure_months: number;
  loan_purpose: string;
  gstin?: string;
  udyam_number?: string;
  pan_number?: string;
  application_details: Values;
  submit_immediately: true;
};

export function MsmeApplicationForm({ submitting, onSubmit }: { submitting: boolean; onSubmit: (payload: MsmeApplicationSubmission) => Promise<void> }) {
  const [form, setForm] = useState<Values>(() => structuredClone(initialValues));
  const [formError, setFormError] = useState('');
  const update = (section: string, key: string, nextValue: any) => setForm((current) => ({
    ...current,
    [section]: { ...current[section], [key]: nextValue },
  }));
  const updateMany = (section: string, patch: Record<string, any>) => setForm((current) => ({
    ...current,
    [section]: { ...current[section], ...patch },
  }));
  const value = (section: string, key: string) => form[section][key];
  const setOwners = (rows: Row[]) => update('section_20', 'owners', rows);
  const setAssociates = (rows: Row[]) => update('section_21', 'associateConcerns', rows);

  const registeredEmail = String(value('section_02', 'registeredEmail') ?? '');
  const factoryEmail = String(value('section_02', 'factoryEmail') ?? '');
  const registeredEmailError = registeredEmail.trim() && !registeredEmail.includes('@') ? "Email ID must contain '@' to be valid." : undefined;
  const factoryEmailError = factoryEmail.trim() && !factoryEmail.includes('@') ? "Email ID must contain '@' to be valid." : undefined;

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setFormError('');
    if (!registeredEmail.trim() || !registeredEmail.includes('@')) {
      setFormError("Registered office Email ID must contain '@' to be valid.");
      return;
    }
    if (factoryEmail.trim() && !factoryEmail.includes('@')) {
      setFormError("Factory / shop Email ID must contain '@' to be valid.");
      return;
    }
    const owner = (form.section_20.owners as Row[])[0];
    const amountInr = Number(form.header.requestedAmount) || 0;
    if (amountInr < 50000 || amountInr > 20000000 || !owner?.name?.trim() || !form.section_22.loanPurpose.trim()) {
      setFormError('Enter at least one owner/director, a loan purpose, and an amount between ₹50,000 and ₹2 crore.');
      return;
    }
    const date = form.section_15.establishmentDate ? new Date(`${form.section_15.establishmentDate}T00:00:00`) : new Date();
    const vintage = Math.max(0, (Date.now() - date.getTime()) / (365.25 * 24 * 60 * 60 * 1000));
    const purpose = form.section_22.loanPurpose.trim();
    const payload: MsmeApplicationSubmission = {
      business_name: form.section_01.enterpriseName.trim(),
      constitution: form.section_07.constitution,
      owner_name: owner.name.trim(),
      sector: form.section_16.existingActivity || form.section_16.proposedActivity || 'MSME',
      state: form.section_02.registeredState,
      district: form.section_02.registeredDistrict,
      vintage_years: Number(vintage.toFixed(2)),
      annual_turnover_ttm_inr: null,
      product_code: 'WORKING_CAPITAL_TERM',
      requested_amount_inr: amountInr,
      requested_tenure_months: 36,
      loan_purpose: purpose,
      gstin: form.section_09.gstin || undefined,
      udyam_number: form.section_11.udyamNumber || undefined,
      pan_number: form.section_04.panNumber || undefined,
      application_details: {
        ...form,
        header: { ...form.header, requestedAmountInr: amountInr },
      },
      submit_immediately: true,
    };
    await onSubmit(payload);
  };

  return <form onSubmit={submit} className="w-full min-w-0 space-y-4">
    <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50/60 p-3 sm:p-4">
      <div className="flex flex-col gap-1 border-b border-slate-200 pb-4 sm:flex-row sm:items-end sm:justify-between"><div><h2 className="text-base font-semibold text-slate-900">Loan Request & Enterprise Profile</h2><p className="mt-1 text-xs text-slate-500">Fields marked with * are needed to submit; other details are conditional or optional.</p></div><div className="text-xs text-slate-400">All amounts in INR unless stated</div></div>

      <div className="space-y-3">
        <DocumentFirstAutofill
          onApplyAutofill={(data: AutofillPayload) => {
            setForm((prev) => {
              const next = { ...prev };
              if (data.enterpriseName && !prev.section_01.enterpriseName) {
                next.section_01 = { ...prev.section_01, enterpriseName: data.enterpriseName };
              }
              if (data.panNumber && !prev.section_04.panNumber) {
                next.section_04 = { ...prev.section_04, panNumber: data.panNumber };
              }
              if (data.gstin && !prev.section_09.gstin) {
                next.section_09 = { ...prev.section_09, gstRegistered: 'Yes', gstin: data.gstin };
              }
              if (data.udyamNumber && !prev.section_11.udyamNumber) {
                next.section_11 = { ...prev.section_11, udyamNumber: data.udyamNumber };
              }
              if (data.registeredAddress || data.district || data.state || data.pincode || data.mobile) {
                next.section_02 = {
                  ...prev.section_02,
                  registeredAddress: prev.section_02.registeredAddress || data.registeredAddress || '',
                  registeredDistrict: prev.section_02.registeredDistrict || data.district || '',
                  registeredState: prev.section_02.registeredState || data.state || '',
                  registeredPin: prev.section_02.registeredPin || data.pincode || '',
                  registeredMobile: prev.section_02.registeredMobile || data.mobile || '',
                };
              }
              if (data.gender && !prev.section_08.gender) {
                next.section_08 = { ...prev.section_08, gender: data.gender };
              }
              if (data.ownerName || data.ownerDob || data.fatherSpouse || data.registeredAddress || data.aadhaarMasked || data.mobile) {
                const owners = [...(prev.section_20.owners as Row[])];
                const first = { ...owners[0] };
                if (data.ownerName && !first.name) first.name = data.ownerName;
                if (data.ownerDob && !first.dateOfBirth) {
                  const m = data.ownerDob.match(/^(\d{2})[/-](\d{2})[/-](\d{4})$/);
                  first.dateOfBirth = m ? `${m[3]}-${m[2]}-${m[1]}` : data.ownerDob;
                }
                if (data.fatherSpouse && !first.fatherSpouse) first.fatherSpouse = data.fatherSpouse;
                if (data.mobile && !first.mobile) first.mobile = data.mobile;
                if (data.registeredAddress && !first.residentialAddress) first.residentialAddress = data.registeredAddress;
                if (data.aadhaarMasked && !first.aadhaarOrDin) first.aadhaarOrDin = data.aadhaarMasked;
                owners[0] = first;
                next.section_20 = { ...prev.section_20, owners };
              }
              return next;
            });
          }}
          onVoicePopulate={(field: string, val: string) => {
            if (field === 'enterpriseName') update('section_01', 'enterpriseName', val);
            else if (field === 'registeredAddress') update('section_02', 'registeredAddress', val);
            else if (field === 'loanPurpose') update('section_22', 'loanPurpose', val);
            else if (field === 'ownerName') {
              const owners = [...(form.section_20.owners as Row[])];
              owners[0] = { ...owners[0], name: val };
              setOwners(owners);
            }
          }}
        />
        <NumberedSection number={1} title="Name of the Enterprise"><TextField label="Enterprise / legal name" value={value('section_01','enterpriseName')} onChange={(v) => update('section_01','enterpriseName',v)} required placeholder="Registered business name" /></NumberedSection>
        <NumberedSection number={2} title="Registered & Factory Address">
          <div className="space-y-3"><div><div className="mb-2 text-[11px] font-semibold text-slate-700">Registered office</div><div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3"><TextField label="Address" value={value('section_02','registeredAddress')} onChange={(v)=>update('section_02','registeredAddress',v)} required className="sm:col-span-2 lg:col-span-3"/><LocationSelectFields city={value('section_02','registeredCity')} district={value('section_02','registeredDistrict')} state={value('section_02','registeredState')} onChange={(patch)=>updateMany('section_02',{ ...(patch.city !== undefined ? { registeredCity: patch.city } : {}), ...(patch.district !== undefined ? { registeredDistrict: patch.district } : {}), ...(patch.state !== undefined ? { registeredState: patch.state } : {}) })} required/><TextField label="PIN code" type="text" maxLength={6} value={value('section_02','registeredPin')} onChange={(v)=>update('section_02','registeredPin',v)} required className="max-w-[12rem]"/><TextField label="Email ID" type="email" value={value('section_02','registeredEmail')} onChange={(v)=>update('section_02','registeredEmail',v)} error={registeredEmailError} required/><TextField label="Mobile number" type="tel" value={value('section_02','registeredMobile')} onChange={(v)=>update('section_02','registeredMobile',v)} required className="max-w-[14rem]"/><TextField label="Telephone number" type="tel" value={value('section_02','registeredTelephone')} onChange={(v)=>update('section_02','registeredTelephone',v)} className="max-w-[14rem]"/></div></div>
            <div className="border-t border-slate-100 pt-3"><div className="mb-2 text-[11px] font-semibold text-slate-700">Factory / shop (if different)</div><div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3"><TextField label="Address" value={value('section_02','factoryAddress')} onChange={(v)=>update('section_02','factoryAddress',v)} className="sm:col-span-2 lg:col-span-3"/><LocationSelectFields city={value('section_02','factoryCity')} district={value('section_02','factoryDistrict')} state={value('section_02','factoryState')} onChange={(patch)=>updateMany('section_02',{ ...(patch.city !== undefined ? { factoryCity: patch.city } : {}), ...(patch.district !== undefined ? { factoryDistrict: patch.district } : {}), ...(patch.state !== undefined ? { factoryState: patch.state } : {}) })}/><TextField label="PIN code" maxLength={6} value={value('section_02','factoryPin')} onChange={(v)=>update('section_02','factoryPin',v)} className="max-w-[12rem]"/><TextField label="Email ID" type="email" value={value('section_02','factoryEmail')} onChange={(v)=>update('section_02','factoryEmail',v)} error={factoryEmailError}/><TextField label="Mobile number" type="tel" value={value('section_02','factoryMobile')} onChange={(v)=>update('section_02','factoryMobile',v)} className="max-w-[14rem]"/><TextField label="Telephone number" type="tel" value={value('section_02','factoryTelephone')} onChange={(v)=>update('section_02','factoryTelephone',v)} className="max-w-[14rem]"/></div></div></div>
        </NumberedSection>
      </div>

      <div className="grid items-start gap-3 lg:grid-cols-2">
        <NumberedSection number={3} title="Premises"><SelectField label="Premises status" value={value('section_03','premisesStatus')} onChange={(v)=>update('section_03','premisesStatus',v)} options={['Owned','Rented','Leased']} required/></NumberedSection>
        <NumberedSection number={4} title="PAN Card Number"><TextField label="Enterprise / proprietor PAN" value={value('section_04','panNumber')} onChange={(v)=>update('section_04','panNumber',v.toUpperCase())} required maxLength={10} placeholder="ABCDE1234F"/></NumberedSection>
      </div>

      <div className="grid items-stretch gap-3 lg:grid-cols-2">
        <NumberedSection number={5} title="Passport Number" description="If the applicant does not have a passport, record that declaration."><div className="grid gap-3 sm:grid-cols-2"><SelectField label="Passport status" value={value('section_05','passportAvailable')} onChange={(v)=>update('section_05','passportAvailable',v)} options={['Available','Not available']} required/><TextField label="Passport number" value={value('section_05','passportNumber')} onChange={(v)=>update('section_05','passportNumber',v)} required={value('section_05','passportAvailable')==='Available'} className="max-w-[14rem]"/></div></NumberedSection>
        <NumberedSection number={6} title="KYC Details" description="Select the identity proof and enter its reference number."><div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3"><TextField label="KYC reference number" value={value('section_06','kycNumber')} onChange={(v)=>update('section_06','kycNumber',v)} className="max-w-[14rem]"/><SelectField label="Identity proof" value={value('section_06','idProofType')} onChange={(v)=>update('section_06','idProofType',v)} options={['Passport','Voter ID','PAN Card','Driving Licence','Job Card','Aadhaar Card','Identity Card']} required/><TextField label="Identity proof number" value={value('section_06','idProofNumber')} onChange={(v)=>update('section_06','idProofNumber',v)} required/><SelectField label="Address proof" value={value('section_06','addressProofType')} onChange={(v)=>update('section_06','addressProofType',v)} options={['Electricity bill','Telephone bill','Bank statement','Employer letter','Public authority letter','Ration card']} required/><TextField label="Address proof reference number" value={value('section_06','addressProofNumber')} onChange={(v)=>update('section_06','addressProofNumber',v)} required labelClassName="whitespace-nowrap text-[10px] tracking-tight"/></div></NumberedSection>
      </div>

      <div className="grid items-start gap-3 lg:grid-cols-2">
        <NumberedSection number={7} title="Constitution"><SelectField label="Legal constitution" value={value('section_07','constitution')} onChange={(v)=>update('section_07','constitution',v)} options={['Individual','Proprietorship','Partnership','Private Limited Company','Limited Company','Trust','Society','LLP','Others']} required/></NumberedSection>
        <NumberedSection number={8} title="Gender" description="Complete for an individual applicant."><SelectField label="Gender" value={value('section_08','gender')} onChange={(v)=>update('section_08','gender',v)} options={['Male','Female','Other','Prefer not to say']} required={value('section_07','constitution')==='Individual'}/></NumberedSection>
      </div>

      <div className="grid items-start gap-3 lg:grid-cols-2">
        <NumberedSection number={9} title="GST Registered"><div className="grid gap-3 sm:grid-cols-2"><SelectField label="GST registered?" value={value('section_09','gstRegistered')} onChange={(v)=>update('section_09','gstRegistered',v)} options={['Yes','No']} required/><TextField label="GSTIN" value={value('section_09','gstin')} onChange={(v)=>update('section_09','gstin',v.toUpperCase())} required={value('section_09','gstRegistered')==='Yes'} maxLength={15}/></div></NumberedSection>
        <NumberedSection number={10} title="Trade Licence Number" description="If applicable."><TextField label="Trade licence number" value={value('section_10','tradeLicenseNumber')} onChange={(v)=>update('section_10','tradeLicenseNumber',v)}/></NumberedSection>
      </div>

      <div className="grid items-start gap-3 lg:grid-cols-2">
        <NumberedSection number={11} title="Udyam Registration Number"><TextField label="Udyam Registration Number (URN)" value={value('section_11','udyamNumber')} onChange={(v)=>update('section_11','udyamNumber',v.toUpperCase())} maxLength={24} note="Enter if registered."/></NumberedSection>
        <NumberedSection number={12} title="Udyam Assist Certificate"><TextField label="Udyam Assist Certificate (UAC) number" value={value('section_12','udyamAssistNumber')} onChange={(v)=>update('section_12','udyamAssistNumber',v)} note="Complete if applicable."/></NumberedSection>
      </div>

      <div className="grid items-start gap-3 lg:grid-cols-2">
        <NumberedSection number={13} title="EXIM Registration Code"><TextField label="EXIM registration code" value={value('section_13','eximCode')} onChange={(v)=>update('section_13','eximCode',v)} note="For import/export businesses, if applicable."/></NumberedSection>
        <NumberedSection number={14} title="MSME Classification as per URN"><SelectField label="Classification" value={value('section_14','msmeClassification')} onChange={(v)=>update('section_14','msmeClassification',v)} options={['Micro','Small','Medium']} note="Use the classification on the Udyam record, when available."/></NumberedSection>
      </div>

      <div className="grid items-stretch gap-3 lg:grid-cols-[18rem_minmax(0,1fr)]">
        <NumberedSection number={15} title="Date of Establishment / Incorporation"><TextField label="Establishment / incorporation date" type="date" value={value('section_15','establishmentDate')} onChange={(v)=>update('section_15','establishmentDate',v)} required className="max-w-[16rem]"/></NumberedSection>
        <NumberedSection number={16} title="Activity"><div className="grid gap-3 sm:grid-cols-2"><TextField label="Existing activity" value={value('section_16','existingActivity')} onChange={(v)=>update('section_16','existingActivity',v)} required={!value('section_16','proposedActivity')} placeholder="Current business activity"/><TextField label="Activity since" value={value('section_16','activitySince')} onChange={(v)=>update('section_16','activitySince',v)} placeholder="Year / date"/><TextField label="Proposed activity" value={value('section_16','proposedActivity')} onChange={(v)=>update('section_16','proposedActivity',v)} required={!value('section_16','existingActivity')} placeholder="New or expanded activity"/><Field label="New unit"><span className="flex h-[35px] items-center gap-2 rounded-md border border-slate-200 bg-white px-3 text-[13px] text-slate-700"><input type="checkbox" checked={Boolean(value('section_16','isNewUnit'))} onChange={(e)=>update('section_16','isNewUnit',e.target.checked)} className="accent-violet-700"/>This is a new unit</span></Field></div></NumberedSection>
      </div>

      <div className="space-y-3">
        <NumberedSection number={17} title="Place Where Loan is Required"><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3"><TextField label="Preferred branch" value={value('section_17','branch')} onChange={(v)=>update('section_17','branch',v)} note="Optional"/><LocationSelectFields city={value('section_17','city')} district={value('section_17','district')} state={value('section_17','state')} onChange={(patch)=>updateMany('section_17',patch)} required/></div></NumberedSection>
        <NumberedSection number={18} title="ZED Rating"><div className="grid gap-3 sm:grid-cols-2"><SelectField label="Is the unit ZED rated?" value={value('section_18','zedRated')} onChange={(v)=>update('section_18','zedRated',v)} options={['Yes','No']} required/><SelectField label="ZED grade" value={value('section_18','zedGrade')} onChange={(v)=>update('section_18','zedGrade',v)} options={['Silver','Gold']} required={value('section_18','zedRated')==='Yes'}/></div></NumberedSection>
      </div>
        <NumberedSection number={19} title="Relationship with Bank Officials"><div className="grid gap-3 sm:grid-cols-2"><SelectField label="Any relationship with bank officials / bank director?" value={value('section_19','relationshipWithBankOfficial')} onChange={(v)=>update('section_19','relationshipWithBankOfficial',v)} options={['Yes','No']} required/><TextField label="If yes, provide details" value={value('section_19','relationshipDetails')} onChange={(v)=>update('section_19','relationshipDetails',v)} required={value('section_19','relationshipWithBankOfficial')==='Yes'}/></div></NumberedSection>
    </div>

    <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50/60 p-3 sm:p-4">
      <div className="border-b border-slate-200 pb-4"><h2 className="text-base font-semibold text-slate-900">Ownership, Associates & Bank Details</h2><p className="mt-1 text-xs text-slate-500">Add rows only when applicable.</p></div>
      <NumberedSection number={20} title="Proprietor / Partners / Directors / Others" description="List the people who own or manage the enterprise. At least one owner/director is required.">
        <RepeatableRows title="Promoter and owner details" rows={form.section_20.owners} onChange={setOwners} required columns={[
          {key:'name',label:'Full name',required:true},{key:'dateOfBirth',label:'Date of birth',type:'date'}, {key:'fatherSpouse',label:'Father / spouse name'}, {key:'qualification',label:'Academic qualification'}, {key:'since',label:'Director / partner since'}, {key:'shareholding',label:'Shareholding / profit share (%)',type:'number'}, {key:'category',label:'Category (SC/ST/OBC/Minority/Women)'}, {key:'mobile',label:'Mobile number',type:'tel',required:true}, {key:'pan',label:'PAN number',required:true}, {key:'residentialAddress',label:'Residential address'}, {key:'aadhaarOrDin',label:'Aadhaar / DIN number'}, {key:'telephone',label:'Residence telephone',type:'tel'}, {key:'experienceYears',label:'Business experience (years)',type:'number'},
        ]}/>
      </NumberedSection>
      <NumberedSection number={21} title="Associate Concerns and Nature of Associations" description="Add related businesses or entities where an owner has an interest. Optional when none exist.">
        <RepeatableRows title="Associate concerns" rows={form.section_21.associateConcerns} onChange={setAssociates} columns={[
          {key:'name',label:'Name of associate concern'},{key:'address',label:'Address'},{key:'bankingWith',label:'Presently banking with'},{key:'nature',label:'Nature of association'},{key:'interest',label:'Extent / role of owner interest'},
        ]}/>
      </NumberedSection>
      <NumberedSection number={22} title="Bank Relationship & Loan Request" description="Enter your banking relationship and the amount and purpose of this loan request.">
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3"><SelectField label="Existing customer of this bank?" value={value('section_22','existingCustomer')} onChange={(v)=>update('section_22','existingCustomer',v)} options={['Yes','No']} required/>{value('section_22','existingCustomer')==='Yes' ? <><TextField label="Banking with this bank" value={value('section_22','existingBank')} onChange={(v)=>update('section_22','existingBank',v)} required/><TextField label="Customer since (MM/YYYY)" value={value('section_22','existingBankSince')} onChange={(v)=>update('section_22','existingBankSince',v)} required placeholder="MM/YYYY"/></> : value('section_22','existingCustomer')==='No' ? <><TextField label="Other bank / branch" value={value('section_22','otherBankBranch')} onChange={(v)=>update('section_22','otherBankBranch',v)} required/><TextField label="Banking since (MM/YYYY)" value={value('section_22','otherBankSince')} onChange={(v)=>update('section_22','otherBankSince',v)} required placeholder="MM/YYYY"/></> : null}</div>
          <div className="grid gap-3 sm:grid-cols-2">
            <TextField label="Requested loan amount (₹)" type="number" value={value('header','requestedAmount')} onChange={(v)=>update('header','requestedAmount',v)} required min={50000} max={20000000} step={1000} placeholder="e.g. 500000" className="max-w-sm" />
            <TextField label="Loan purpose" value={value('section_22','loanPurpose')} onChange={(v)=>update('section_22','loanPurpose',v)} required placeholder="How will the loan be used?" />
          </div>
        </div>
      </NumberedSection>
    </div>

    <div className="sticky bottom-0 z-10 -mx-1 flex flex-col gap-3 border-t border-slate-200 bg-white/95 px-3 py-3 backdrop-blur sm:flex-row sm:items-center sm:justify-between">
      <div className="text-xs text-slate-500"><span className="text-rose-500">*</span> Required fields · Loan amount must be between ₹50,000 and ₹2 crore.</div>
      {formError && <p role="alert" className="text-xs font-medium text-rose-700">{formError}</p>}
      <button type="submit" disabled={submitting} className="inline-flex items-center justify-center gap-2 rounded-full bg-violet-900 px-6 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-violet-800 disabled:cursor-wait disabled:opacity-60"><IconFileCheck size={17}/>{submitting ? 'Submitting application…' : 'Submit application'}</button>
    </div>
  </form>;
}
