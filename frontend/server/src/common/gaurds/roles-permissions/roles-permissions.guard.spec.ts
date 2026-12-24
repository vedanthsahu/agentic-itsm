import { Reflector } from '@nestjs/core';
import { RolesPermissionsGuard } from './roles-permissions.guard';

describe('RolesPermissionsGuard', () => {
  let reflector: Reflector;
  let guard: RolesPermissionsGuard;

  beforeEach(() => {
    reflector = new Reflector();
    guard = new RolesPermissionsGuard(reflector);
  });

  it('should be defined', () => {
    expect(guard).toBeDefined();
  });
});
