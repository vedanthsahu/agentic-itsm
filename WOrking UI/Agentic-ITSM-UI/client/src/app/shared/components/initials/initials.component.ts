import { CommonModule } from "@angular/common";
import { Component, Input } from "@angular/core";
import { AVATAR_GRADIENTS } from "./gradient.constant";

@Component({
  selector: "app-initials",
  standalone: true,
  imports: [CommonModule],
  templateUrl: "./initials.component.html",
  styleUrl: "./initials.component.scss",
})
export class InitialsComponent {
  gradientBackground: string =
    AVATAR_GRADIENTS[Math.floor(Math.random() * AVATAR_GRADIENTS.length)];
  private _fullName: string = "";

  @Input() rounded: boolean = false;
  @Input() size: number = 0;
  @Input() showAvatar: boolean = false;
  @Input()
  set fullName(name: string) {
    this._fullName = name || "";
  }

  get fullName(): string {
    return this._fullName;
  }

  get initials(): string {
    return this._fullName
      .split(" ")
      .map((word) => word[0]?.toUpperCase())
      .slice(0, 3)
      .join("");
  }
}
