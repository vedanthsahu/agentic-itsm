import { Component, OnInit } from '@angular/core';
import { ReactiveFormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterModule } from '@angular/router';
import { TabViewChangeEvent, TabViewModule } from 'primeng/tabview';
import { ButtonModule } from 'primeng/button';
import { DividerModule } from 'primeng/divider';
import { DropdownModule } from 'primeng/dropdown';
import { MenuModule } from 'primeng/menu';
import { StyleClassModule } from 'primeng/styleclass';
import { TooltipModule } from 'primeng/tooltip';
import { TableModule } from 'primeng/table';
import { CheckboxModule } from 'primeng/checkbox';
import { CalendarModule } from 'primeng/calendar';
import { OverlayPanelModule } from 'primeng/overlaypanel';
import { HeaderComponent } from '../../core/components/header/header.component';
import { CommonModule } from '@angular/common';

@Component({
  selector: 'app-manage',
  standalone: true,
  imports: [
    CommonModule,
    TabViewModule,
    TableModule,
    CheckboxModule,
    StyleClassModule,
    ButtonModule,
    DropdownModule,
    ReactiveFormsModule,
    DividerModule,
    CalendarModule,
    MenuModule,
    OverlayPanelModule,
    TooltipModule,
    RouterModule,
    HeaderComponent
  ],
  templateUrl: './manage.component.html',
  styleUrl: './manage.component.scss'
})
export class ManageComponent implements OnInit {
  title= '';
  tabs: { title: string; route: string }[] = [];
  activeIndex = 0;
  tabRouteIndex: Record<string, number> = {
    'tenants':0,
    'tenant-users':1,
    'users':2
  };

  constructor(
    private readonly router: Router,
    private readonly route: ActivatedRoute,
  ) {}
  
  ngOnInit(): void {
    const route = this.router.url.split('/'); 
    const [parentRoute] = route.slice(1, route.length);

    if (parentRoute === 'superadmin') {
      this.title = 'Super Admin'
      this.tabs = [
        { title: 'Tenants', route: 'tenants' },
        { title: 'Tenant Users', route: 'tenant-users' },
        { title: 'Models', route: 'models' },
      ];
    } else if(parentRoute === 'admin'){
      this.title = 'Tenant Admin'
      this.tabs = [
        {title: 'Users',route:'users'},
        {title: 'Document Category', route: 'doc-category'},
        {title: 'Role Config', route: 'role-config'},
        {title: 'Permission Config', route: 'permission-config'},
      ]
    }

    // Set the active index based on the current route
    const currentRoute = route[route.length - 1];
    this.activeIndex = this.tabs.findIndex((tab) => tab.route === currentRoute) || 0;
  }

  onTabChange(event: any) {
    const tabRoute = this.tabs[event.index]?.route;
    this.router.navigate([tabRoute], { relativeTo: this.route });
  }
}
