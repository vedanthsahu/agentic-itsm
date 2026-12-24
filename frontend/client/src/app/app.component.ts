import { ChangeDetectorRef, Component } from '@angular/core';
import { Router, RouterOutlet } from '@angular/router';
import { FooterComponent } from './core/components/footer/footer.component';
import { SidebarComponent } from './shared/components/sidebar/sidebar.component';
import { ConfirmDialogModule } from 'primeng/confirmdialog';
import { ToastModule } from 'primeng/toast';
import { DialogService, DynamicDialogRef } from 'primeng/dynamicdialog';
import { ConfirmationService, MessageService } from 'primeng/api';
import { AuthService } from './core/services/auth.service';
import { CommonModule } from '@angular/common';
import { LoaderComponent } from './shared/components/loader/loader.component';

const standaloneComponents = [
  FooterComponent,
  SidebarComponent,
];

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [
    RouterOutlet,
    ConfirmDialogModule,
    ToastModule,
    CommonModule,
    ...standaloneComponents,
  ],
  providers: [DialogService, ConfirmationService,DynamicDialogRef],
  templateUrl: './app.component.html',
  styleUrl: './app.component.scss',
})
export class AppComponent {
  title = 'AgenticItsm';
  isUserLoggedIn: boolean = false;

  ngOnInit(){
    this.authService.loadUserData()
    this.isUserLoggedIn=this.authService.isAuthenticated()
  }

  constructor(
    private readonly authService: AuthService,
    private cd: ChangeDetectorRef,
    public router: Router
  ) {
    this.authService.userLoggedIn.subscribe((userLoggedIn: boolean) => {
      this.isUserLoggedIn = userLoggedIn;
    });
 
  }
}
