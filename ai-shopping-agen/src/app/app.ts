import { DatePipe } from '@angular/common';
import { Component, computed, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { HttpErrorResponse } from '@angular/common/http';
import { ShoppingApi, SearchStatusResponse, ShoppingDeal, VerificationStatus } from '../core/services/shopping-api';

@Component({
  selector: 'app-root',
  imports: [DatePipe, ReactiveFormsModule],
  templateUrl: './app.html',
})
export class App {
  private readonly formBuilder = inject(FormBuilder);
  private readonly shoppingApi = inject(ShoppingApi);

  protected readonly isSubmitting = signal(false);
  protected readonly searchResult = signal<SearchStatusResponse | null>(null);
  protected readonly errorMessage = signal('');
  protected readonly dealsMessage = signal('');
  protected readonly activeSection = signal('search');

  protected readonly searchForm = this.formBuilder.nonNullable.group({
    query: ['', [Validators.required, Validators.minLength(3), Validators.maxLength(1000)]],
    budget: ['', [Validators.pattern(/^\d+(\.\d{1,2})?$/)]],
    city: [''],
    state: [''],
    includeLocalStores: [false],
  });

  protected readonly hasSearchResult = computed(() => this.searchResult() !== null);

  protected submitSearch(): void {
    this.errorMessage.set('');
    this.dealsMessage.set('');
    this.searchResult.set(null);

    if (this.searchForm.invalid) {
      this.searchForm.markAllAsTouched();
      return;
    }

    const value = this.searchForm.getRawValue();
    const includeLocalStores = value.includeLocalStores;

    if (includeLocalStores && !value.city.trim() && !value.state.trim()) {
      this.errorMessage.set('Enter a city or state to include physical stores.');
      return;
    }

    const payload = {
      query: value.query.trim(),
      budget_amount: value.budget ? Number(value.budget) : null,
      currency: 'INR' as const,
      country: 'India',
      state: value.state.trim() || null,
      city: value.city.trim() || null,
      condition: 'new',
      specifications: {},
      preferred_retailers: [
        'Amazon India',
        'Flipkart',
        'Croma',
        'Reliance Digital',
        'Vijay Sales',
      ],
      include_local_stores: includeLocalStores,
    };

    this.isSubmitting.set(true);
    this.shoppingApi.createSearch(payload).subscribe({
      next: (result) => {
        this.searchResult.set(result);
        this.isSubmitting.set(false);
        if (result.status === 'failed') {
          this.dealsMessage.set('The shopping agent could not complete this request. See the warning below.');
        } else if (result.status === 'partial') {
          this.dealsMessage.set('The agent returned an answer, but some live-research evidence could not be confirmed.');
        } else {
          this.dealsMessage.set('The LangGraph shopping agent returned its research response.');
        }
      },
      error: (error: HttpErrorResponse) => {
        this.isSubmitting.set(false);
        this.errorMessage.set(this.getErrorMessage(error));
      },
    });
  }

  protected fieldVerification(deal: ShoppingDeal, fieldName: string): VerificationStatus {
    const evidence = deal.source_evidence.filter((source) =>
      source.field_supported.includes(fieldName),
    );

    if (evidence.some((source) => source.verification_status === 'verified')) {
      return 'verified';
    }
    if (evidence.some((source) => source.verification_status === 'partially_verified')) {
      return 'partially_verified';
    }
    if (evidence.some((source) => source.verification_status === 'unavailable')) {
      return 'unavailable';
    }
    return 'not_verified';
  }

  protected verificationLabel(status: VerificationStatus): string {
    switch (status) {
      case 'verified':
        return 'Verified from page';
      case 'partially_verified':
        return 'Page read · field not confirmed';
      case 'unavailable':
        return 'Unavailable';
      default:
        return 'Not verified';
    }
  }

  protected fieldEvidenceSummary(deal: ShoppingDeal, fieldName: string): string {
    const evidence = deal.source_evidence.filter((source) =>
      source.field_supported.includes(fieldName),
    );
    if (!evidence.length) {
      return 'No field-specific source evidence has been recorded.';
    }

    return evidence
      .map(
        (source) =>
          `${source.source_name} · ${source.checked_at} · ${source.url}\n${source.evidence_summary}`,
      )
      .join('\n\n');
  }

  protected hasPageReadEvidence(deal: ShoppingDeal): boolean {
    return deal.source_evidence.some(
      (source) =>
        source.source_type === 'retailer_product_page' &&
        source.field_supported.includes('product_page_content') &&
        source.verification_status === 'partially_verified',
    );
  }

  protected setActiveSection(section: string): void {
    this.activeSection.set(section);
  }

  private getErrorMessage(error: HttpErrorResponse): string {
    if (error.status === 0) {
      return 'Cannot reach the backend. Start the FastAPI server and try again.';
    }

    const detail = error.error?.detail;
    if (typeof detail === 'string') {
      return detail;
    }
    if (detail?.message) {
      return detail.message;
    }

    return `The search request failed (${error.status}). Please try again.`;
  }
}
