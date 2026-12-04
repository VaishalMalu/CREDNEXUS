export type UserRole = 'borrower' | 'credit_officer' | 'admin';
export type Language = 'en' | 'ta' | 'hi';

export interface AuthUser {
  user_id: string;
  email: string;
  full_name: string;
  role: UserRole;
  preferred_language: Language;
}
