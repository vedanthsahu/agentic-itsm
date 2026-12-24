export interface Preferences {
  theme: string;
  language: string;
  notifications: boolean;
  _id: string;
}

export interface User {
  user_email: string;
  first_name: string;
  last_name: string;
  roles: string[];
  permissions: string[];
  user_id: string;
  tenant_id: string;
  session_id: string;
  preferences: Preferences;
}

export interface LoginResponse {
  message: string;
  access_token: string;
  user: User;
}
