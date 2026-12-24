import { ChangeDetectorRef, Component, OnInit } from '@angular/core';
import { SidebarModule } from 'primeng/sidebar';
import { ButtonModule } from 'primeng/button';
import { StyleClassModule } from 'primeng/styleclass';
import { RippleModule } from 'primeng/ripple';
import { provideAnimations } from '@angular/platform-browser/animations';
import { Router, RouterModule } from '@angular/router';
import { CommonModule } from '@angular/common';
import { AuthService } from '../../../core/services/auth.service';
import { ConfirmationService } from 'primeng/api';
import { RoleAccessService } from '../../../core/services/role-access.service';

@Component({
  selector: 'app-sidebar',
  standalone: true,
  imports: [
    RippleModule,
    StyleClassModule,
    ButtonModule,
    SidebarModule,
    RouterModule,
    CommonModule,
  ],
  templateUrl: './sidebar.component.html',
  styleUrl: './sidebar.component.scss',
  providers: [provideAnimations()],
})
export class SidebarComponent implements OnInit {
  sidebarVisible = true;
  loggedInUser: any;
  userRole: any;
  openSecondaryNav: any = {
    teamMatrics: false,
  };
  permissions = {
    new_chat: false,
    upload_docs: false,
    voice_support: false,
    super_admin: false,
    tenant_admin: false,
    // service_now: false,
    service_now_offline: false,
    service_now_live: false,
    mortgage_chat_bot: false
  }

  constructor(
    private cdr: ChangeDetectorRef,
    private readonly authService: AuthService,
    private confirmationService: ConfirmationService,
    private router: Router,
    private roleAccessService: RoleAccessService
  ) {}
  ngOnInit(): void {
    const userData = localStorage.getItem('user');
    this.loggedInUser = userData ? JSON.parse(userData) : null;
    this.userRole = this.loggedInUser?.roles?.[0];
    // Navigate to /superadmin if user role is Super Admin
    if (this.userRole === 'super_admin') {
      this.router.navigate(['/superadmin']);
    }
    this.setPermissions();
  }

  onActiveClassChange(navHeader: string, event: any) {
    event.stopPropagation();
    setTimeout(() => {
      this.openSecondaryNav[navHeader] = !this.openSecondaryNav[navHeader];
      this.cdr.detectChanges(); // Manually trigger change detection
    }, 300);
  }

  logout() {
    this.confirmationService.confirm({
      message: `Are you sure you want to <strong>Logout?</strong>`,
      header: 'Logout',
      icon: 'pi pi-sign-out',
      acceptButtonStyleClass: 'p-button-danger p-button-text',
      rejectButtonStyleClass: 'p-button-text p-button-text',
      acceptIcon: 'none',
      rejectIcon: 'none',
      accept: () => {
        this.authService.logout();
      },
    });
  }

  setPermissions() {
    this.permissions.new_chat = this.roleAccessService.canAccessModule('new_chat');
    this.permissions.upload_docs = this.roleAccessService.canAccessModule('knowledge_base');
    this.permissions.voice_support = this.roleAccessService.canAccessModule('voice_assistant');
    this.permissions.super_admin = this.roleAccessService.canAccessModule('super_admin');
    this.permissions.tenant_admin = this.roleAccessService.canAccessModule('tenant_admin');
    this.permissions.service_now_live = this.roleAccessService.canAccessModule('service_now_live');
    this.permissions.service_now_offline = this.roleAccessService.canAccessModule('service_now_offline');
    this.permissions.mortgage_chat_bot = this.roleAccessService.canAccessModule('mortgage_chat_bot');
  }
}
