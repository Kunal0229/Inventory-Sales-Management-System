/**
 * ML API Service
 * Provides TypeScript interfaces and functions for communicating with the ML backend
 */

import { API_BASE_URL, authHeaders } from "../auth";

const ML_BASE_URL = `${API_BASE_URL}/api/ml`;

// ==================== TYPES ====================

export interface ForecastPoint {
  date: string;
  predicted_demand: number;
}

export interface ForecastSummary {
  total_predicted_demand: number;
  avg_daily_predicted: number;
  min_predicted: number;
  max_predicted: number;
  avg_daily_historical: number;
  historical_period_days: number;
}

export interface HistoricalActual {
  date: string;
  quantity_sold: number;
}

export interface ProductForecastResponse {
  success: boolean;
  product_id: number;
  model_used: string | null;
  forecast_horizon: number;
  generated_at: string;
  predictions: ForecastPoint[];
  summary: ForecastSummary;
  historical_actuals: HistoricalActual[];
  confidence: string;
  fallback_reason: string | null;
  forecast_method?: "recursive" | "static";
  error?: string;
}

export interface AllForecastsResponse {
  generated_at: string;
  forecast_horizon: number;
  products: Record<number, ProductForecastResponse>;
}

export interface DemandForecastData {
  avg_daily_demand: number;
  daily_demand_std: number;
  total_predicted_30d: number;
  model_used: string | null;
  confidence: string;
}

export interface CalculationsData {
  safety_stock: number;
  reorder_point: number;
  days_until_stockout: number | null;
  risk_level: "critical" | "high" | "medium" | "low" | "none" | "unknown";
}

export interface RecommendationData {
  needs_reorder: boolean;
  recommended_reorder_quantity: number;
  suggested_order_date: string | null;
  reasoning: string;
}

export interface AssumptionsData {
  lead_time_days: number;
  lead_time_source: "provided" | "default";
  safety_stock_z_score: number;
  service_level: string;
}

export interface ProductInventoryAnalysis {
  product_id: number;
  success: boolean;
  current_stock: number;
  reorder_level: number;
  lead_time_days: number;
  forecast_horizon_days: number;
  product_name: string | null;
  category: string | null;
  price: number | null;
  demand_forecast: DemandForecastData;
  calculations: CalculationsData;
  recommendation: RecommendationData;
  assumptions: AssumptionsData;
  error?: string;
}

export interface AllInventoryAnalysisResponse {
  generated_at: string;
  forecast_horizon: number;
  summary: {
    total_products_analyzed: number;
    products_with_forecasts: number;
    high_risk_products: number;
    products_needing_reorder: number;
    total_reorder_value: number;
  };
  products: Record<number, ProductInventoryAnalysis>;
}

export interface ReorderRecommendation {
  product_id: number;
  product_name: string | null;
  category: string | null;
  current_stock: number;
  risk_level: "critical" | "high" | "medium" | "low" | "none" | "unknown";
  days_until_stockout: number | null;
  recommended_reorder_quantity: number;
  reasoning: string;
  avg_daily_demand: number;
  price: number | null;
  estimated_cost: number;
}

export interface ReorderRecommendationsResponse {
  generated_at: string;
  total_recommendations: number;
  recommendations: ReorderRecommendation[];
}

export interface ModelInfo {
  product_id: number;
  model_name: string;
  saved_at: string;
  train_size: number;
  test_size: number;
  cv_scores: Record<string, number>;
  test_metrics: Record<string, number>;
}

export interface ModelsListResponse {
  models: ModelInfo[];
}

export interface ModelMetricsResponse {
  product_id: number;
  model_name: string;
  cv_scores: Record<string, number>;
  test_metrics: Record<string, number>;
  train_size: number;
  test_size: number;
  saved_at: string;
}

export interface RetrainRequest {
  days_back: number;
}

export interface RetrainResponse {
  retrained_at: string;
  results: Record<string, unknown>;
}

export interface MLHealthResponse {
  status: "healthy" | "degraded";
  model_directory: string;
  models_available: boolean;
  dependencies: {
    scikit_learn: boolean;
    xgboost: boolean;
    pandas: boolean;
    numpy: boolean;
    joblib: boolean;
  };
}

// ==================== API FUNCTIONS ====================

async function fetchWithAuth<T>(url: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(url, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(),
      ...options.headers,
    },
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: "Request failed" }));
    throw new Error(error.detail || `HTTP error ${response.status}`);
  }

  return response.json();
}

// --- Forecast Endpoints ---

export async function getProductForecast(
  productId: number,
  horizon: number = 30,
  daysBack: number = 365
): Promise<ProductForecastResponse> {
  return fetchWithAuth<ProductForecastResponse>(
    `${ML_BASE_URL}/forecast/${productId}?horizon=${horizon}&days_back=${daysBack}`
  );
}

export async function getAllForecasts(
  horizon: number = 30,
  daysBack: number = 365,
  minHistory: number = 14
): Promise<AllForecastsResponse> {
  return fetchWithAuth<AllForecastsResponse>(
    `${ML_BASE_URL}/forecasts?horizon=${horizon}&days_back=${daysBack}&min_history=${minHistory}`
  );
}

// --- Inventory Optimization Endpoints ---

export async function analyzeProductInventory(request: {
  product_id: number;
  current_stock: number;
  reorder_level: number;
  lead_time_days?: number;
  forecast_horizon?: number;
}): Promise<ProductInventoryAnalysis> {
  return fetchWithAuth<ProductInventoryAnalysis>(`${ML_BASE_URL}/inventory-risk`, {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export async function analyzeAllInventory(
  forecastHorizon: number = 30
): Promise<AllInventoryAnalysisResponse> {
  return fetchWithAuth<AllInventoryAnalysisResponse>(
    `${ML_BASE_URL}/inventory-risk?forecast_horizon=${forecastHorizon}`
  );
}

export async function getReorderRecommendations(
  forecastHorizon: number = 30,
  riskLevels: string[] = ["critical", "high", "medium"]
): Promise<ReorderRecommendationsResponse> {
  const riskParam = riskLevels.join(",");
  return fetchWithAuth<ReorderRecommendationsResponse>(
    `${ML_BASE_URL}/reorder-recommendations?forecast_horizon=${forecastHorizon}&risk_levels=${riskParam}`
  );
}

// --- Model Management Endpoints ---

export async function listModels(): Promise<ModelsListResponse> {
  return fetchWithAuth<ModelsListResponse>(`${ML_BASE_URL}/models`);
}

export async function getModelMetrics(productId: number): Promise<ModelMetricsResponse> {
  return fetchWithAuth<ModelMetricsResponse>(`${ML_BASE_URL}/model-metrics/${productId}`);
}

export async function retrainAllModels(daysBack: number = 365): Promise<RetrainResponse> {
  return fetchWithAuth<RetrainResponse>(`${ML_BASE_URL}/train`, {
    method: "POST",
    body: JSON.stringify({ days_back: daysBack }),
  });
}

export async function trainProductModel(
  productId: number,
  daysBack: number = 365
): Promise<RetrainResponse> {
  return fetchWithAuth<RetrainResponse>(`${ML_BASE_URL}/train/${productId}?days_back=${daysBack}`, {
    method: "POST",
  });
}

// --- Health Check ---

export async function checkMLHealth(): Promise<MLHealthResponse> {
  return fetchWithAuth<MLHealthResponse>(`${ML_BASE_URL}/health`);
}

// ==================== HELPER FUNCTIONS ====================

export function getRiskColor(riskLevel: string): string {
  const colors: Record<string, string> = {
    critical: "text-red-400 bg-red-500/10 border-red-500/20",
    high: "text-orange-400 bg-orange-500/10 border-orange-500/20",
    medium: "text-yellow-400 bg-yellow-500/10 border-yellow-500/20",
    low: "text-blue-400 bg-blue-500/10 border-blue-500/20",
    none: "text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
    unknown: "text-slate-400 bg-slate-500/10 border-slate-500/20",
  };
  return colors[riskLevel] || colors.unknown;
}

export function getRiskLabel(riskLevel: string): string {
  const labels: Record<string, string> = {
    critical: "CRITICAL - Out of Stock",
    high: "HIGH - Stockout within 7 days",
    medium: "MEDIUM - Stockout within 14 days",
    low: "LOW - Stockout within 30 days",
    none: "NONE - Adequate stock",
    unknown: "UNKNOWN - Insufficient data",
  };
  return labels[riskLevel] || riskLevel;
}

export function getConfidenceColor(confidence: string): string {
  const colors: Record<string, string> = {
    high: "text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
    medium: "text-yellow-400 bg-yellow-500/10 border-yellow-500/20",
    low: "text-orange-400 bg-orange-500/10 border-orange-500/20",
    fallback: "text-slate-400 bg-slate-500/10 border-slate-500/20",
  };
  return colors[confidence] || colors.fallback;
}

export function formatForecastForChart(forecast: ProductForecastResponse): Array<{
  date: string;
  predicted: number;
  lower?: number;
  upper?: number;
  actual?: number;
}> {
  const historicalMap = new Map(
    forecast.historical_actuals.map((h) => [h.date, h.quantity_sold])
  );

  return forecast.predictions.map((p) => ({
    date: p.date,
    predicted: p.predicted_demand,
    actual: historicalMap.get(p.date),
  }));
}