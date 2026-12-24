import { ComponentFixture, TestBed } from '@angular/core/testing';

import { DocCategoryComponent } from './doc-category.component';
import { testProviders } from '../../../../../testing/providers';

describe('DocCategoryComponent', () => {
  let component: DocCategoryComponent;
  let fixture: ComponentFixture<DocCategoryComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [DocCategoryComponent],
      providers: testProviders,
    })
    .compileComponents();

    fixture = TestBed.createComponent(DocCategoryComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
