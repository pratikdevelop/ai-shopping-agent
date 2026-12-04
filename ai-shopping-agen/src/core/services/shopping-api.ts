import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

declare global {
  interface Window {
    __APP_CONFIG__?: {
      apiBaseUrl?: string;
    };
  }
}

export interface ProductSearchRequest {
  query: string;
  budget_amount: number | null;
  currency: 'INR';
  country: string;
  state: string | null;
  city: string | null;
  condition: string;
  specifications: Record<string, string>;
  preferred_retailers: string[];
  include_local_stores: boolean;
}

export type VerificationStatus = 'verified' | 'partially_verified' | 'not_verified' | 'unavailable';
export type AvailabilityStatus = 'in_stock' | 'out_of_stock' | 'unknown';

export interface ShoppingProductIdentity {
  canonical_name: string;
  brand: string | null;
  model_number: string | null;
  variant_attributes: Record<string, string | number | boolean>;
  condition: string;
  match_confidence: string | null;
  match_notes: string | null;
}

export interface ShoppingSourceEvidence {
  source_name: string;
  source_type: string;
  url: string;
  checked_at: string;
  field_supported: string[];
  evidence_summary: string;
  verification_status: VerificationStatus;
}

export interface ShoppingOffer {
  offer_type: string;
  description: string;
  discount_amount: string | null;
  calculation_details: string | null;
  eligible_payment_method: string | null;
  minimum_purchase: string | null;
  valid_from: string | null;
  valid_until: string | null;
  eligibility_conditions: string[];
  is_conditional: boolean;
  verification_status: VerificationStatus;
  source_evidence: ShoppingSourceEvidence[];
}

export interface ShoppingDeal {
  deal_id: string;
  product_identity: ShoppingProductIdentity;
  retailer_name: string;
  seller_name: string | null;
  product_url: string | null;
  listed_price: string | null;
  currency: string;
  shipping_cost: string | null;
  mandatory_fees: string | null;
  verified_unconditional_discount: string | null;
  unverified_discount_notes: string | null;
  standard_payable_price: string | null;
  rating: string | null;
  review_count: number | null;
  availability_status: AvailabilityStatus;
  local_store_status: string | null;
  delivery_estimate: string | null;
  availability_notes: string | null;
  warranty_details: string | null;
  return_policy: string | null;
  offers: ShoppingOffer[];
  source_evidence: ShoppingSourceEvidence[];
  checked_at: string;
  data_completeness: string | null;
  value_score: string | null;
}

export interface SearchStatusResponse {
  search_id: string;
  status: 'queued' | 'running' | 'partial' | 'completed' | 'failed' | 'cancelled';
  mode: string;
  query: string;
  message: string;
  warnings: string[];
  answer: string | null;
  deals: ShoppingDeal[];
  created_at: string;
  completed_at: string | null;
}

export interface SearchDealsResponse {
  search_id: string;
  status: SearchStatusResponse['status'];
  mode: string;
  deals: ShoppingDeal[];
  answer: string | null;
  warnings: string[];
}

@Injectable({ providedIn: 'root' })
export class ShoppingApi {
  private readonly http = inject(HttpClient);
  private readonly apiOrigin =
    typeof window !== 'undefined'
      ? (window.__APP_CONFIG__?.apiBaseUrl ?? '').replace(/\/+$/, '')
      : '';
  private readonly baseUrl = `${this.apiOrigin}/api/v1/shopping`;

  createSearch(payload: ProductSearchRequest): Observable<SearchStatusResponse> {
    return this.http.post<SearchStatusResponse>(`${this.baseUrl}/search`, payload);
  }

  getDeals(searchId: string): Observable<SearchDealsResponse> {
    return this.http.get<SearchDealsResponse>(
      `${this.baseUrl}/search/${encodeURIComponent(searchId)}/deals`,
    );
  }
}
