import { Exclude, Expose, Transform } from 'class-transformer';

export class TenantResponseDto {
  @Expose()
  tenant_id: string;

  @Expose()
  tenant_name: string;

  @Expose()
  domain: string;

  @Expose()
  plan_type: string;

  @Expose()
  max_tokens_per_month: number;

  @Expose()
  max_users: number;

  @Expose()
  is_active: boolean;

  @Expose()
  preferences: {
    theme: string;
    language: string;
  };

  @Exclude()
  users: string[];

  @Expose()
  created_at: Date;

  @Expose()
  updated_at: Date;

  @Expose()
  models: string;

  @Expose()
  @Transform(({ obj }) => obj.billing_info?.billing_email)
  billing_email: string;
}
