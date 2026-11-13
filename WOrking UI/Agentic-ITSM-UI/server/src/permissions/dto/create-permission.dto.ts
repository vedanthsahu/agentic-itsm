export class CreatePermissionDto {
    readonly permission_name: string;
    readonly tenant_id: string;
    readonly description?: string;
    readonly type?: string;     
}
