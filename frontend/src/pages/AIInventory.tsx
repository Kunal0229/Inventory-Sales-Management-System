/**
 * AI Inventory Intelligence Dashboard
 * Provides demand forecasting, inventory optimization, and reorder recommendations
 */

import { useEffect, useState, useCallback } from "react";
import {
  AreaChart,
  Area,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import {
  TrendingUp,
  AlertTriangle,
  Package,
  RefreshCw,
  Brain,
  Target,
  Warehouse,
  ArrowUpRight,
  Calendar,
  Settings,
  ChevronDown,
  HelpCircle,
} from "lucide-react";
import { formatCurrency, type AppSettings } from "../settings";
import {
  getAllForecasts,
  analyzeAllInventory,
  getReorderRecommendations,
  listModels,
  checkMLHealth,
  retrainAllModels,
  trainProductModel,
  type ProductInventoryAnalysis,
  type ModelInfo,
  type AllForecastsResponse,
  type AllInventoryAnalysisResponse,
  type ReorderRecommendationsResponse,
  type ModelsListResponse,
  type MLHealthResponse,
  type RetrainResponse,
  getRiskColor,
  getRiskLabel,
  getConfidenceColor,
  formatForecastForChart,
} from "../services/ml";

type ForecastHorizon = 7 | 14 | 30;
type ActiveTab = "forecast" | "risk" | "reorder" | "models";

interface AIInventoryProps {
  appSettings: AppSettings;
}

export default function AIInventory({ appSettings }: AIInventoryProps) {
  const [activeTab, setActiveTab] = useState<ActiveTab>("forecast");
  const [forecastHorizon, setForecastHorizon] = useState<ForecastHorizon>(30);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [partialErrors, setPartialErrors] = useState<string[]>([]);

  // Data states
  const [forecasts, setForecasts] = useState<AllForecastsResponse | null>(null);
  const [inventoryAnalysis, setInventoryAnalysis] = useState<AllInventoryAnalysisResponse | null>(null);
  const [reorderRecommendations, setReorderRecommendations] = useState<ReorderRecommendationsResponse | null>(null);
  const [models, setModels] = useState<ModelsListResponse | null>(null);
  const [health, setHealth] = useState<MLHealthResponse | null>(null);

  // UI states
  const [selectedProductId, setSelectedProductId] = useState<number | null>(null);
  const [riskFilter, setRiskFilter] = useState<string[]>(["critical", "high", "medium"]);
  const [sortConfig, setSortConfig] = useState<{ key: string; direction: "asc" | "desc" }>({ key: "risk_level", direction: "asc" });

  // Load all data with independent error handling per API
  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    setPartialErrors([]);

    // Use Promise.allSettled to handle partial failures gracefully
    const results = await Promise.allSettled([
      getAllForecasts(forecastHorizon, 365, 14),
      analyzeAllInventory(forecastHorizon),
      getReorderRecommendations(forecastHorizon, riskFilter),
      listModels(),
      checkMLHealth(),
    ]);

    const errors: string[] = [];

    // Handle each result independently
    if (results[0].status === "fulfilled") {
      setForecasts(results[0].value);
    } else {
      errors.push(`Forecasts: ${results[0].reason?.message || "Failed"}`);
      setForecasts(null);
    }

    if (results[1].status === "fulfilled") {
      setInventoryAnalysis(results[1].value);
    } else {
      errors.push(`Inventory Risk: ${results[1].reason?.message || "Failed"}`);
      setInventoryAnalysis(null);
    }

    if (results[2].status === "fulfilled") {
      setReorderRecommendations(results[2].value);
    } else {
      errors.push(`Reorder: ${results[2].reason?.message || "Failed"}`);
      setReorderRecommendations(null);
    }

    if (results[3].status === "fulfilled") {
      setModels(results[3].value);
    } else {
      errors.push(`Models: ${results[3].reason?.message || "Failed"}`);
      setModels(null);
    }

    if (results[4].status === "fulfilled") {
      setHealth(results[4].value);
    } else {
      errors.push(`Health: ${results[4].reason?.message || "Failed"}`);
      setHealth(null);
    }

    // Only show error if ALL requests failed
    if (results.every(r => r.status === "rejected")) {
      setError("All AI services unavailable: " + errors.join(", "));
    } else if (errors.length > 0) {
      // Show partial failure warning but don't block the UI
      setPartialErrors(errors);
      console.warn("Partial AI data load failures:", errors);
    }

    setLoading(false);
  }, [forecastHorizon, riskFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Risk level order for sorting
  const riskOrder = { critical: 0, high: 1, medium: 2, low: 3, none: 4, unknown: 5 };

  // Sort products by risk level and days until stockout
  const sortedProducts = Object.values(inventoryAnalysis?.products || {})
    .filter((p) => p.success)
    .sort((a, b) => {
      const riskA = riskOrder[a.calculations.risk_level as keyof typeof riskOrder] || 99;
      const riskB = riskOrder[b.calculations.risk_level as keyof typeof riskOrder] || 99;
      if (riskA !== riskB) return riskA - riskB;
      return (a.calculations.days_until_stockout || 999) - (b.calculations.days_until_stockout || 999);
    });

  const handleHorizonChange = (horizon: ForecastHorizon) => {
    setForecastHorizon(horizon);
    setSelectedProductId(null);
  };

  const handleRiskFilterChange = (level: string) => {
    setRiskFilter((prev) =>
      prev.includes(level) ? prev.filter((l) => l !== level) : [...prev, level]
    );
  };

  const handleSort = (key: string) => {
    setSortConfig((prev) => ({
      key,
      direction: prev.key === key && prev.direction === "asc" ? "desc" : "asc",
    }));
  };

  const formatDate = (dateStr: string) => {
    return new Date(dateStr).toLocaleDateString("en-US", { month: "short", day: "numeric" });
  };

  if (loading && !forecasts) {
    return (
      <div className="flex min-h-[calc(100vh-80px)] items-center justify-center p-8">
        <div className="flex items-center gap-3 rounded-2xl border border-white/10 bg-white/[0.035] px-5 py-4 text-slate-300 shadow-xl shadow-black/20">
          <div className="h-5 w-5 animate-spin rounded-full border-2 border-violet-500 border-t-transparent" />
          Loading AI Intelligence...
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <section className="p-8">
        <div className="rounded-2xl border border-red-500/30 bg-red-500/10 p-6 text-red-200 shadow-xl shadow-black/20">
          <div className="flex items-center gap-3">
            <AlertTriangle size={24} />
            <div>
              <p className="font-semibold">Failed to load AI data</p>
              <p className="text-sm text-red-300">{error}</p>
            </div>
          </div>
          <button
            onClick={loadData}
            className="mt-4 rounded-lg border border-violet-500/30 bg-violet-500/10 px-4 py-2 text-violet-300 hover:bg-violet-500/20 transition"
          >
            <RefreshCw size={16} className="inline mr-2" />
            Retry
          </button>
        </div>
      </section>
    );
  }

  return (
    <section className="space-y-7 p-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <p className="text-sm text-slate-400 flex items-center gap-2">
            <Brain className="text-violet-400" size={16} />
            AI Inventory Intelligence
          </p>
          <h3 className="mt-1 text-3xl font-bold">
            Demand Forecasting &amp; Stock Optimization
          </h3>
        </div>

        <div className="flex items-center gap-3">
          {/* Horizon Selector */}
          <div className="flex items-center gap-2">
            <Calendar size={16} className="text-slate-400" />
            <select
              value={forecastHorizon}
              onChange={(e) => handleHorizonChange(Number(e.target.value) as ForecastHorizon)}
              className="rounded-lg border border-white/10 bg-[#111622] px-3 py-1.5 text-sm text-slate-300 outline-none focus:border-violet-500/50"
            >
              <option value={7}>7 Days</option>
              <option value={14}>14 Days</option>
              <option value={30}>30 Days</option>
            </select>
          </div>

          {/* Refresh Button */}
          <button
            onClick={loadData}
            disabled={loading}
            className="flex items-center gap-2 rounded-lg border border-white/10 bg-white/[0.04] px-4 py-2 text-sm text-slate-300 hover:bg-white/[0.08] transition disabled:opacity-50"
          >
            <RefreshCw size={16} className={loading ? "animate-spin" : ""} />
            Refresh
          </button>

          {/* Health Indicator */}
          {health && (
            <div className={`flex items-center gap-2 rounded-lg px-3 py-1.5 text-xs ${
              health.models_available
                ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/20"
                : "bg-orange-500/10 text-orange-400 border border-orange-500/20"
            }`}>
              <span className={`h-2 w-2 rounded-full ${health.models_available ? "bg-emerald-400" : "bg-orange-400"}`} />
              {health.models_available ? "Models Ready" : "No Models"}
            </div>
          )}
        </div>
      </div>

      {/* Partial Errors Warning Banner */}
      {partialErrors.length > 0 && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-amber-200 shadow-xl shadow-black/20">
          <div className="flex items-start gap-3">
            <AlertTriangle size={20} className="shrink-0" />
            <div className="flex-1">
              <p className="font-semibold">Partial Data Load Failure</p>
              <p className="mt-1 text-sm text-amber-300">
                Some AI data sections could not be loaded. You can still use the available tabs.
              </p>
              <details className="mt-2">
                <summary className="cursor-pointer text-xs text-amber-400 hover:text-amber-300">
                  View failed sections
                </summary>
                <ul className="mt-1 text-xs text-amber-300 space-y-0.5 ml-4 list-disc">
                  {partialErrors.map((err, i) => (
                    <li key={i}>{err}</li>
                  ))}
                </ul>
              </details>
            </div>
            <button
              onClick={loadData}
              className="shrink-0 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs text-amber-300 hover:bg-amber-500/20 transition"
            >
              <RefreshCw size={12} className="inline mr-1" />
              Retry Failed
            </button>
          </div>
        </div>
      )}

      {/* Tab Navigation */}
      <div className="flex gap-2 rounded-xl border border-white/10 bg-white/[0.03] p-1">
        {[
          { id: "forecast", label: "Demand Forecast", icon: TrendingUp },
          { id: "risk", label: "Inventory Risk", icon: AlertTriangle },
          { id: "reorder", label: "Reorder Recommendations", icon: Package },
          { id: "models", label: "Model Performance", icon: Target },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id as ActiveTab)}
            className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition ${
              activeTab === tab.id
                ? "bg-gradient-to-r from-violet-600/80 to-purple-600/60 text-white shadow-lg shadow-violet-600/20"
                : "text-slate-400 hover:text-white hover:bg-white/[0.05]"
            }`}
          >
            <tab.icon size={16} />
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      {activeTab === "forecast" && (
        <ForecastTab
          forecasts={forecasts}
          inventoryAnalysis={inventoryAnalysis}
          selectedProductId={selectedProductId}
          setSelectedProductId={setSelectedProductId}
          forecastHorizon={forecastHorizon}
          formatDate={formatDate}
        />
      )}

      {activeTab === "risk" && (
        <RiskTab
          inventoryAnalysis={inventoryAnalysis}
          sortedProducts={sortedProducts}
          riskFilter={riskFilter}
          handleRiskFilterChange={handleRiskFilterChange}
          sortConfig={sortConfig}
          handleSort={handleSort}
          appSettings={appSettings}
          getRiskColor={getRiskColor}
        />
      )}

      {activeTab === "reorder" && (
        <ReorderTab
          reorderRecommendations={reorderRecommendations}
          appSettings={appSettings}
          getRiskColor={getRiskColor}
        />
      )}

      {activeTab === "models" && (
        <ModelsTab
          models={models}
          onRefresh={loadData}
        />
      )}
    </section>
  );
}

// ==================== FORECAST TAB ====================

function ForecastTab({
  forecasts,
  inventoryAnalysis,
  selectedProductId,
  setSelectedProductId,
  forecastHorizon,
  formatDate,
}: {
  forecasts: AllForecastsResponse | null;
  inventoryAnalysis: AllInventoryAnalysisResponse | null;
  selectedProductId: number | null;
  setSelectedProductId: (id: number | null) => void;
  forecastHorizon: number;
  formatDate: (dateStr: string) => string;
}) {
  const productIds = Object.keys(forecasts?.products || {}).map(Number);
  const selectedForecast = selectedProductId ? forecasts?.products[selectedProductId] || null : null;

  if (!forecasts || productIds.length === 0) {
    return (
      <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-8 text-center">
        <Brain size={48} className="mx-auto text-slate-500" />
        <p className="mt-4 text-lg text-slate-300">No forecast data available</p>
        <p className="mt-2 text-sm text-slate-500">
          Train models from the Model Performance tab or ensure products have sufficient sales history.
        </p>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-4 gap-5">
      {/* Product Selector Sidebar */}
      <div className="lg:col-span-1">
        <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-5">
          <h4 className="font-semibold flex items-center gap-2">
            <Package size={18} className="text-violet-400" />
            Select Product
          </h4>
          <p className="mt-1 text-xs text-slate-500">
            {productIds.length} product{productIds.length !== 1 ? "s" : ""} with forecasts
          </p>

          <div className="mt-4 max-h-[60vh] overflow-y-auto space-y-2">
            {productIds.map((productId) => {
              const forecast = forecasts.products[productId];
              const inventory = inventoryAnalysis?.products[productId];
              const isSelected = selectedProductId === productId;
              const riskLevel = inventory?.calculations.risk_level || "unknown";

              return (
                <button
                  key={productId}
                  onClick={() => setSelectedProductId(isSelected ? null : productId)}
                  className={`w-full rounded-xl p-3 text-left transition ${
                    isSelected
                      ? "bg-gradient-to-r from-violet-600/30 to-purple-600/20 border border-violet-500/30"
                      : "border border-white/5 hover:border-white/10 hover:bg-white/[0.02]"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className={`truncate font-medium ${isSelected ? "text-white" : "text-slate-200"}`}>
                        {forecast.summary?.total_predicted_demand ? (
                          <>
                            {inventory?.product_name || `Product #${productId}`}
                          </>
                        ) : (
                          inventory?.product_name || `Product #${productId}`
                        )}
                      </p>
                      <p className="mt-1 text-xs text-slate-400">
                        {forecast.model_used
                          ? `Model: ${forecast.model_used} • ${forecast.confidence} confidence`
                          : forecast.fallback_reason
                          ? `Fallback: ${forecast.fallback_reason}`
                          : "No model available"}
                      </p>
                      <p className="mt-1 text-xs text-violet-400">
                        {forecast.summary.total_predicted_demand > 0
                          ? `Predicted: ${forecast.summary.total_predicted_demand.toFixed(1)} units (${forecastHorizon}d)`
                          : "Insufficient data"}
                      </p>
                    </div>
                    <span className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${getRiskColor(riskLevel)}`}>
                      {riskLevel.toUpperCase()}
                    </span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Forecast Chart & Details */}
      <div className="lg:col-span-3 space-y-5">
        {selectedForecast ? (
          <>
            {/* Forecast Chart */}
            <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-5">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h4 className="font-semibold flex items-center gap-2">
                    <TrendingUp size={18} className="text-violet-400" />
                    {inventoryAnalysis?.products[selectedProductId!]?.product_name || `Product #${selectedProductId}`}
                  </h4>
                  <p className="text-sm text-slate-400">
                    {forecastHorizon}-day demand forecast • Model:{" "}
                    <span className="font-mono text-violet-400">
                      {selectedForecast.model_used || "Moving Average (fallback)"}
                    </span>
                    {selectedForecast.fallback_reason && (
                      <span className="ml-2 text-orange-400">(Fallback: {selectedForecast.fallback_reason})</span>
                    )}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <span className={`rounded-full px-3 py-1 text-xs font-semibold ${getConfidenceColor(selectedForecast.confidence)}`}>
                    {selectedForecast.confidence.toUpperCase()} CONFIDENCE
                  </span>
                </div>
              </div>

              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={formatForecastForChart(selectedForecast)} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                    <defs>
                      <linearGradient id="forecastArea" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#8b5cf6" stopOpacity={0.3} />
                        <stop offset="95%" stopColor="#8b5cf6" stopOpacity={0} />
                      </linearGradient>
                      <linearGradient id="confidenceArea" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.15} />
                        <stop offset="95%" stopColor="#3b82f6" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" vertical={false} />
                    <XAxis
                      dataKey="date"
                      tickFormatter={formatDate}
                      tick={{ fill: "#94a3b8", fontSize: 11 }}
                      axisLine={{ stroke: "#ffffff10" }}
                      tickLine={false}
                    />
                    <YAxis
                      tick={{ fill: "#94a3b8", fontSize: 11 }}
                      axisLine={{ stroke: "#ffffff10" }}
                      tickLine={false}
                      tickFormatter={(v) => v >= 1000 ? `${(v/1000).toFixed(1)}k` : v.toFixed(0)}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0d111c",
                        border: "1px solid #ffffff1a",
                        borderRadius: "12px",
                        boxShadow: "0 10px 40px rgba(0,0,0,0.5)",
                      }}
                      labelFormatter={(label: unknown) => formatDate(String(label))}
                      // eslint-disable-next-line @typescript-eslint/no-explicit-any
                      formatter={(value: any, name: any) => [value?.toFixed(2) ?? "0", name]}
                    />
                    <Legend />
                    {/* Confidence interval area */}
                    <Area
                      type="monotone"
                      dataKey="upper"
                      stackId="confidence"
                      stroke="none"
                      fill="url(#confidenceArea)"
                    />
                    <Area
                      type="monotone"
                      dataKey="lower"
                      stackId="confidence"
                      stroke="none"
                      fill="url(#confidenceArea)"
                    />
                    {/* Predicted line */}
                    <Area
                      type="monotone"
                      dataKey="predicted"
                      stroke="#8b5cf6"
                      strokeWidth={2}
                      fill="url(#forecastArea)"
                      dot={false}
                      activeDot={{ r: 6, fill: "#8b5cf6", strokeWidth: 2 }}
                    />
                    {/* Actual line (if available) */}
                    {selectedForecast.historical_actuals.length > 0 && (
                      <Line
                        type="monotone"
                        dataKey="actual"
                        stroke="#22c55e"
                        strokeWidth={2}
                        strokeDasharray="5 5"
                        dot={false}
                        activeDot={{ r: 6, fill: "#22c55e", strokeWidth: 2 }}
                      />
                    )}
                  </AreaChart>
                </ResponsiveContainer>
              </div>

              {/* Summary Stats */}
              <div className="mt-5 grid grid-cols-2 md:grid-cols-4 gap-4">
                <ForecastStatCard
                  label="Total Predicted"
                  value={selectedForecast.summary.total_predicted_demand.toFixed(1)}
                  suffix="units"
                  color="violet"
                />
                <ForecastStatCard
                  label="Avg Daily"
                  value={selectedForecast.summary.avg_daily_predicted.toFixed(2)}
                  suffix="units/day"
                  color="blue"
                />
                <ForecastStatCard
                  label="Min Daily"
                  value={selectedForecast.summary.min_predicted.toFixed(2)}
                  suffix="units"
                  color="emerald"
                />
                <ForecastStatCard
                  label="Max Daily"
                  value={selectedForecast.summary.max_predicted.toFixed(2)}
                  suffix="units"
                  color="amber"
                />
              </div>
            </div>

            {/* Inventory Details */}
            {inventoryAnalysis?.products[selectedProductId!] && (
              <InventoryDetailCard
                inventory={inventoryAnalysis.products[selectedProductId!]}
                getRiskColor={getRiskColor}
                getRiskLabel={getRiskLabel}
              />
            )}
          </>
        ) : (
          <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-8 text-center">
            <TrendingUp size={48} className="mx-auto text-slate-500" />
            <p className="mt-4 text-lg text-slate-300">Select a product to view forecast</p>
            <p className="mt-2 text-sm text-slate-500">Click on a product from the list to see detailed predictions</p>
          </div>
        )}

        {/* All Products Summary Table */}
        <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-5">
          <h4 className="font-semibold flex items-center gap-2">
            <Package size={18} className="text-violet-400" />
            All Products Forecast Summary
          </h4>
          <p className="mt-1 text-sm text-slate-400">
            {forecastHorizon}-day predictions for {productIds.length} products
          </p>

          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-white/10 text-slate-400">
                  <th className="text-left p-3">Product</th>
                  <th className="text-right p-3">Total Predicted</th>
                  <th className="text-right p-3">Avg Daily</th>
                  <th className="text-right p-3">Model</th>
                  <th className="text-center p-3">Confidence</th>
                  <th className="text-center p-3">Risk</th>
                </tr>
              </thead>
              <tbody>
                {productIds.map((productId) => {
                  const forecast = forecasts.products[productId];
                  const inventory = inventoryAnalysis?.products[productId];
                  const riskLevel = inventory?.calculations.risk_level || "unknown";

                  return (
                    <tr
                      key={productId}
                      className={`border-b border-white/5 transition hover:bg-white/[0.02] ${
                        selectedProductId === productId ? "bg-violet-500/10" : ""
                      }`}
                      onClick={() => setSelectedProductId(selectedProductId === productId ? null : productId)}
                      style={{ cursor: "pointer" }}
                    >
                      <td className="p-3">
                        <div className="font-medium text-slate-200">{inventory?.product_name || `Product #${productId}`}</div>
                        <div className="text-xs text-slate-500">{inventory?.category || "N/A"}</div>
                      </td>
                      <td className="text-right p-3 font-mono text-violet-400">
                        {forecast.summary.total_predicted_demand.toFixed(1)}
                      </td>
                      <td className="text-right p-3 font-mono text-blue-400">
                        {forecast.summary.avg_daily_predicted.toFixed(2)}
                      </td>
                      <td className="text-right p-3 text-xs font-mono text-slate-400">
                        {forecast.model_used || "Fallback"}
                      </td>
                      <td className="text-center p-3">
                        <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${getConfidenceColor(forecast.confidence)}`}>
                          {forecast.confidence.toUpperCase()}
                        </span>
                      </td>
                      <td className="text-center p-3">
                        <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${getRiskColor(riskLevel)}`}>
                          {riskLevel.toUpperCase()}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}

function ForecastStatCard({
  label,
  value,
  suffix,
  color,
}: {
  label: string;
  value: string;
  suffix: string;
  color: "violet" | "blue" | "emerald" | "amber";
}) {
  const colorClasses: Record<string, string> = {
    violet: "from-violet-500/20 to-purple-500/5 text-violet-400",
    blue: "from-blue-500/20 to-cyan-500/5 text-blue-400",
    emerald: "from-emerald-500/20 to-green-500/5 text-emerald-400",
    amber: "from-amber-500/20 to-yellow-500/5 text-amber-400",
  };

  return (
    <div className="rounded-xl border border-white/10 bg-white/[0.03] p-4">
      <p className="text-xs text-slate-500">{label}</p>
      <div className="mt-1 flex items-baseline gap-1">
        <span className="text-2xl font-bold">{value}</span>
        <span className="text-xs text-slate-500">{suffix}</span>
      </div>
      <div className="mt-2 h-1.5 rounded-full bg-white/5">
        <div className="h-full rounded-full bg-gradient-to-r" style={{ width: "100%" }}>
          <div className="h-full rounded-full bg-gradient-to-r" style={{ background: `linear-gradient(to right, ${colorClasses[color].split(" ")[0].replace("from-", "").replace("to-", "")})` }} />
        </div>
      </div>
    </div>
  );
}

// ==================== INVENTORY DETAIL CARD ====================

function InventoryDetailCard({
  inventory,
  getRiskColor,
  getRiskLabel,
}: {
  inventory: ProductInventoryAnalysis;
  getRiskColor: (level: string) => string;
  getRiskLabel: (level: string) => string;
}) {
  const { calculations, recommendation, demand_forecast, assumptions } = inventory;

  return (
    <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-5">
      <h4 className="font-semibold flex items-center gap-2">
        <Warehouse size={18} className="text-violet-400" />
        Inventory Analysis &amp; Recommendations
      </h4>

      {/* Risk Badge */}
      <div className="mt-4 flex items-center gap-3 flex-wrap">
        <span className={`rounded-full px-4 py-1.5 text-sm font-semibold ${getRiskColor(calculations.risk_level)}`}>
          {getRiskLabel(calculations.risk_level)}
        </span>
        {calculations.days_until_stockout !== null && (
          <span className="flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-1.5 text-sm">
            <Calendar size={14} className="text-slate-400" />
            <span>
              {calculations.days_until_stockout === 0
                ? "Out of stock"
                : `${calculations.days_until_stockout} days until stockout`}
            </span>
          </span>
        )}
        {recommendation.needs_reorder && (
          <span className="flex items-center gap-1.5 rounded-lg border border-orange-500/30 bg-orange-500/10 px-3 py-1.5 text-sm text-orange-300">
            <AlertTriangle size={14} />
            Reorder recommended
          </span>
        )}
      </div>

      {/* Key Metrics */}
      <div className="mt-5 grid grid-cols-2 md:grid-cols-4 gap-4">
        <DetailMetric
          label="Current Stock"
          value={String(inventory.current_stock)}
          icon={<Package size={18} />}
          color="blue"
        />
        <DetailMetric
          label="Reorder Point"
          value={calculations.reorder_point.toFixed(1)}
          icon={<Target size={18} />}
          color="amber"
        />
        <DetailMetric
          label="Safety Stock"
          value={calculations.safety_stock.toFixed(1)}
          icon={<AlertTriangle size={18} />}
          color="orange"
        />
        <DetailMetric
          label="Recommended Order"
          value={recommendation.recommended_reorder_quantity.toFixed(1)}
          icon={<ArrowUpRight size={18} />}
          color="emerald"
        />
      </div>

      {/* Demand Forecast Metrics */}
      <div className="mt-5 grid grid-cols-2 md:grid-cols-4 gap-4">
        <DetailMetric
          label="Avg Daily Demand"
          value={demand_forecast.avg_daily_demand.toFixed(2)}
          suffix="units/day"
          icon={<TrendingUp size={18} />}
          color="violet"
        />
        <DetailMetric
          label="Demand Std Dev"
          value={demand_forecast.daily_demand_std.toFixed(2)}
          icon={<HelpCircle size={18} />}
          color="slate"
        />
        <DetailMetric
          label="30-Day Predicted"
          value={demand_forecast.total_predicted_30d.toFixed(1)}
          suffix="units"
          icon={<Calendar size={18} />}
          color="purple"
        />
        <DetailMetric
          label="Lead Time"
          value={`${assumptions.lead_time_days} days`}
          icon={<Calendar size={18} />}
          color="cyan"
        />
      </div>

      {/* Recommendation Reasoning */}
      <div className="mt-5 rounded-xl border border-white/10 bg-white/[0.03] p-4">
        <p className="font-medium flex items-center gap-2">
          <Target size={16} className="text-violet-400" />
          Recommendation
        </p>
        <p className="mt-2 text-sm text-slate-300">{recommendation.reasoning}</p>
        {recommendation.suggested_order_date && (
          <p className="mt-2 text-xs text-slate-500">
            Suggested order date: <span className="font-mono">{recommendation.suggested_order_date}</span>
          </p>
        )}
      </div>

      {/* Assumptions */}
      <details className="mt-4 group">
        <summary className="flex items-center gap-2 cursor-pointer text-sm text-slate-400 hover:text-slate-300">
          <Settings size={14} />
          Calculation Assumptions
          <ChevronDown size={14} className="ml-auto transition-transform group-open:rotate-180" />
        </summary>
        <div className="mt-3 space-y-2 text-sm text-slate-300">
          <div className="flex justify-between">
            <span className="text-slate-500">Service Level</span>
            <span className="font-mono">{assumptions.service_level}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500">Z-Score</span>
            <span className="font-mono">{assumptions.safety_stock_z_score}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500">Lead Time Source</span>
            <span className="font-mono capitalize">{assumptions.lead_time_source}</span>
          </div>
        </div>
      </details>
    </div>
  );
}

function DetailMetric({
  label,
  value,
  suffix,
  icon,
  color,
}: {
  label: string;
  value: string;
  suffix?: string;
  icon: React.ReactNode;
  color: "violet" | "blue" | "emerald" | "amber" | "orange" | "slate" | "purple" | "cyan";
}) {
  const colorClasses: Record<string, string> = {
    violet: "from-violet-500/20 to-purple-500/5 text-violet-400",
    blue: "from-blue-500/20 to-cyan-500/5 text-blue-400",
    emerald: "from-emerald-500/20 to-green-500/5 text-emerald-400",
    amber: "from-amber-500/20 to-yellow-500/5 text-amber-400",
    orange: "from-orange-500/20 to-red-500/5 text-orange-400",
    slate: "from-slate-500/20 to-slate-600/5 text-slate-400",
    purple: "from-purple-500/20 to-pink-500/5 text-purple-400",
    cyan: "from-cyan-500/20 to-blue-500/5 text-cyan-400",
  };

  return (
    <div className="rounded-xl border border-white/10 bg-white/[0.03] p-4">
      <div className="flex items-center justify-between">
        <p className="text-xs text-slate-500">{label}</p>
        <div className={`rounded-lg p-2 ${colorClasses[color]}`}>{icon}</div>
      </div>
      <div className="mt-2 flex items-baseline gap-1">
        <span className="text-xl font-bold">{value}</span>
        {suffix && <span className="text-xs text-slate-500">{suffix}</span>}
      </div>
    </div>
  );
}

// ==================== RISK TAB ====================

function RiskTab({
  inventoryAnalysis,
  sortedProducts,
  riskFilter,
  handleRiskFilterChange,
  sortConfig,
  handleSort,
  appSettings,
  getRiskColor,
}: {
  inventoryAnalysis: AllInventoryAnalysisResponse | null;
  sortedProducts: ProductInventoryAnalysis[];
  riskFilter: string[];
  handleRiskFilterChange: (level: string) => void;
  sortConfig: { key: string; direction: "asc" | "desc" };
  handleSort: (key: string) => void;
  appSettings: AppSettings;
  getRiskColor: (level: string) => string;
}) {
  if (!inventoryAnalysis || sortedProducts.length === 0) {
    return (
      <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-8 text-center">
        <AlertTriangle size={48} className="mx-auto text-slate-500" />
        <p className="mt-4 text-lg text-slate-300">No inventory risk data available</p>
        <p className="mt-2 text-sm text-slate-500">
          Ensure products have sales history and models are trained.
        </p>
      </div>
    );
  }

  const filteredProducts = sortedProducts.filter((p) =>
    riskFilter.includes(p.calculations.risk_level)
  );

  const highRiskCount = sortedProducts.filter((p) =>
    ["critical", "high"].includes(p.calculations.risk_level)
  ).length;
  const needsReorderCount = sortedProducts.filter((p) => p.recommendation.needs_reorder).length;

  return (
    <div className="space-y-5">
      {/* Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-5">
        <RiskSummaryCard
          title="Total Products"
          value={String(inventoryAnalysis.summary.total_products_analyzed)}
          icon={<Package size={22} />}
          color="violet"
        />
        <RiskSummaryCard
          title="High Risk"
          value={String(highRiskCount)}
          icon={<AlertTriangle size={22} />}
          color="red"
        />
        <RiskSummaryCard
          title="Needs Reorder"
          value={String(needsReorderCount)}
          icon={<ArrowUpRight size={22} />}
          color="orange"
        />
        <RiskSummaryCard
          title="Reorder Value"
          value={formatCurrency(inventoryAnalysis.summary.total_reorder_value, appSettings.currency)}
          icon={<Target size={22} />}
          color="emerald"
        />
      </div>

      {/* Risk Filter */}
      <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-4">
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-sm text-slate-400">Filter by risk:</span>
          {["critical", "high", "medium", "low", "none", "unknown"].map((level) => (
            <button
              key={level}
              onClick={() => handleRiskFilterChange(level)}
              className={`rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                riskFilter.includes(level)
                  ? getRiskColor(level)
                  : "bg-white/[0.03] text-slate-500 hover:text-slate-300 hover:bg-white/[0.05]"
              }`}
            >
              {level.charAt(0).toUpperCase() + level.slice(1)}
            </button>
          ))}
        </div>
      </div>

      {/* Products Table */}
      <div className="rounded-2xl border border-white/10 bg-white/[0.035] overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-white/10 text-slate-400 bg-white/[0.02]">
                {[
                  { key: "product", label: "Product", sortable: false },
                  { key: "category", label: "Category", sortable: true },
                  { key: "stock", label: "Stock", sortable: true },
                  { key: "reorder_level", label: "Reorder Level", sortable: true },
                  { key: "avg_demand", label: "Avg Daily Demand", sortable: true },
                  { key: "days_until_stockout", label: "Days Until Stockout", sortable: true },
                  { key: "risk_level", label: "Risk Level", sortable: true },
                  { key: "reorder_qty", label: "Recommended Order", sortable: true },
                  { key: "reasoning", label: "Reasoning", sortable: false },
                ].map((col) => (
                  <th
                    key={col.key}
                    className={`p-3 ${col.sortable ? "cursor-pointer hover:text-violet-400" : ""}`}
                    onClick={() => col.sortable && handleSort(col.key)}
                  >
                    <div className="flex items-center gap-1">
                      {col.label}
                      {col.sortable && sortConfig.key === col.key && (
                        <span>{sortConfig.direction === "asc" ? "↑" : "↓"}</span>
                      )}
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filteredProducts.map((product) => (
                <tr key={product.product_id} className="border-b border-white/5 hover:bg-white/[0.02]">
                  <td className="p-3">
                    <div className="font-medium text-slate-200">{product.product_name || `Product #${product.product_id}`}</div>
                    <div className="text-xs text-slate-500">{product.category || "N/A"}</div>
                  </td>
                  <td className="p-3 text-slate-300">{product.category || "N/A"}</td>
                  <td className="p-3 font-mono text-right">
                    {product.current_stock === 0 ? (
                      <span className="text-red-400">{product.current_stock}</span>
                    ) : product.current_stock <= product.reorder_level ? (
                      <span className="text-orange-400">{product.current_stock}</span>
                    ) : (
                      <span className="text-slate-200">{product.current_stock}</span>
                    )}
                  </td>
                  <td className="p-3 text-right font-mono text-slate-400">{product.reorder_level}</td>
                  <td className="p-3 text-right font-mono text-violet-400">
                    {product.demand_forecast.avg_daily_demand.toFixed(2)}
                  </td>
                  <td className="p-3 text-center font-mono">
                    {product.calculations.days_until_stockout !== null ? (
                      product.calculations.days_until_stockout <= 7 ? (
                        <span className="text-red-400">{product.calculations.days_until_stockout}</span>
                      ) : product.calculations.days_until_stockout <= 14 ? (
                        <span className="text-orange-400">{product.calculations.days_until_stockout}</span>
                      ) : product.calculations.days_until_stockout <= 30 ? (
                        <span className="text-yellow-400">{product.calculations.days_until_stockout}</span>
                      ) : (
                        <span className="text-emerald-400">{product.calculations.days_until_stockout}</span>
                      )
                    ) : (
                      <span className="text-slate-500">N/A</span>
                    )}
                  </td>
                  <td className="p-3 text-center">
                    <span className={`rounded-full px-3 py-1 text-xs font-semibold ${getRiskColor(product.calculations.risk_level)}`}>
                      {product.calculations.risk_level.toUpperCase()}
                    </span>
                  </td>
                  <td className="p-3 text-right font-mono text-emerald-400">
                    {product.recommendation.recommended_reorder_quantity.toFixed(1)}
                  </td>
                  <td className="p-3 text-slate-400 max-w-xs truncate" title={product.recommendation.reasoning}>
                    {product.recommendation.reasoning}
                  </td>
                </tr>
              ))}
              {filteredProducts.length === 0 && (
                <tr>
                  <td colSpan={9} className="p-8 text-center text-slate-500">
                    No products match the selected risk filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function RiskSummaryCard({
  title,
  value,
  icon,
  color,
}: {
  title: string;
  value: string;
  icon: React.ReactNode;
  color: "violet" | "red" | "orange" | "emerald" | "blue";
}) {
  const colorClasses: Record<string, string> = {
    violet: "from-violet-500/20 to-purple-500/5 text-violet-400",
    red: "from-red-500/20 to-pink-500/5 text-red-400",
    orange: "from-orange-500/20 to-red-500/5 text-orange-400",
    emerald: "from-emerald-500/20 to-green-500/5 text-emerald-400",
    blue: "from-blue-500/20 to-cyan-500/5 text-blue-400",
  };

  return (
    <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-5 shadow-xl shadow-black/20 backdrop-blur-xl">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-sm text-slate-400">{title}</p>
          <p className="mt-2 text-3xl font-bold">{value}</p>
        </div>
        <div className={`rounded-xl bg-gradient-to-br p-3 ${colorClasses[color]}`}>{icon}</div>
      </div>
    </div>
  );
}

// ==================== REORDER TAB ====================

function ReorderTab({
  reorderRecommendations,
  appSettings,
  getRiskColor,
}: {
  reorderRecommendations: ReorderRecommendationsResponse | null;
  appSettings: AppSettings;
  getRiskColor: (level: string) => string;
}) {
  if (!reorderRecommendations || reorderRecommendations.recommendations.length === 0) {
    return (
      <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-8 text-center">
        <Package size={48} className="mx-auto text-emerald-400" />
        <p className="mt-4 text-lg text-slate-300">No reorder recommendations</p>
        <p className="mt-2 text-sm text-slate-500">
          All products have adequate stock levels for the forecast period.
        </p>
      </div>
    );
  }

  const totalCost = reorderRecommendations.recommendations.reduce(
    (sum, r) => sum + r.estimated_cost,
    0
  );

  return (
    <div className="space-y-5">
      {/* Summary */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-5">
        <RiskSummaryCard
          title="Total Recommendations"
          value={String(reorderRecommendations.total_recommendations)}
          icon={<Package size={22} />}
          color="violet"
        />
        <RiskSummaryCard
          title="Critical/High Risk"
          value={String(
            reorderRecommendations.recommendations.filter((r) =>
              ["critical", "high"].includes(r.risk_level)
            ).length
          )}
          icon={<AlertTriangle size={22} />}
          color="red"
        />
        <RiskSummaryCard
          title="Estimated Cost"
          value={formatCurrency(totalCost, appSettings.currency)}
          icon={<Target size={22} />}
          color="emerald"
        />
        <RiskSummaryCard
          title="Generated"
          value={new Date(reorderRecommendations.generated_at).toLocaleDateString()}
          icon={<Calendar size={22} />}
          color="blue"
        />
      </div>

      {/* Recommendations Table */}
      <div className="rounded-2xl border border-white/10 bg-white/[0.035] overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-white/10 text-slate-400 bg-white/[0.02]">
                <th className="text-left p-3">Product</th>
                <th className="text-left p-3">Category</th>
                <th className="text-center p-3">Risk</th>
                <th className="text-right p-3">Current Stock</th>
                <th className="text-right p-3">Days Left</th>
                <th className="text-right p-3">Avg Daily Demand</th>
                <th className="text-right p-3">Order Qty</th>
                <th className="text-right p-3">Est. Cost</th>
                <th className="text-left p-3">Reasoning</th>
              </tr>
            </thead>
            <tbody>
              {reorderRecommendations.recommendations.map((rec) => (
                <tr key={rec.product_id} className="border-b border-white/5 hover:bg-white/[0.02]">
                  <td className="p-3 font-medium text-slate-200">{rec.product_name || `Product #${rec.product_id}`}</td>
                  <td className="p-3 text-slate-400">{rec.category || "N/A"}</td>
                  <td className="p-3 text-center">
                    <span className={`rounded-full px-3 py-1 text-xs font-semibold ${getRiskColor(rec.risk_level)}`}>
                      {rec.risk_level.toUpperCase()}
                    </span>
                  </td>
                  <td className="p-3 text-right font-mono">
                    {rec.current_stock === 0 ? (
                      <span className="text-red-400">{rec.current_stock}</span>
                    ) : (
                      <span className="text-slate-200">{rec.current_stock}</span>
                    )}
                  </td>
                  <td className="p-3 text-right font-mono">
                    {rec.days_until_stockout !== null
                      ? rec.days_until_stockout <= 7
                        ? <span className="text-red-400">{rec.days_until_stockout}</span>
                        : rec.days_until_stockout <= 14
                        ? <span className="text-orange-400">{rec.days_until_stockout}</span>
                        : <span className="text-yellow-400">{rec.days_until_stockout}</span>
                      : <span className="text-slate-500">N/A</span>
                    }
                  </td>
                  <td className="p-3 text-right font-mono text-violet-400">{rec.avg_daily_demand.toFixed(2)}</td>
                  <td className="p-3 text-right font-mono text-emerald-400 font-semibold">
                    {rec.recommended_reorder_quantity.toFixed(1)}
                  </td>
                  <td className="p-3 text-right font-mono text-amber-400">
                    {formatCurrency(rec.estimated_cost, appSettings.currency)}
                  </td>
                  <td className="p-3 text-slate-400 max-w-xs truncate" title={rec.reasoning}>
                    {rec.reasoning}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

// ==================== MODELS TAB ====================

function ModelsTab({
  models,
  onRefresh,
}: {
  models: ModelsListResponse | null;
  onRefresh: () => void;
}) {
  const [training, setTraining] = useState<{
    status: 'idle' | 'training' | 'success' | 'error';
    message: string;
    results?: RetrainResponse;
  }>({ status: 'idle', message: '' });

  const handleTrainAll = async () => {
    setTraining({ status: 'training', message: 'Training models for all products...' });
    try {
      const result = await retrainAllModels(365);
      setTraining({
        status: 'success',
        message: `Training completed. Retrained at ${new Date(result.retrained_at).toLocaleString()}`,
        results: result
      });
      // onRefresh() will fetch updated models list via loadData()
      onRefresh();
    } catch (error: any) {
      setTraining({
        status: 'error',
        message: error.message || 'Training failed. Admin access required.'
      });
    }
  };

  const handleTrainProduct = async (productId: number) => {
    setTraining({ status: 'training', message: `Training model for product #${productId}...` });
    try {
      const result = await trainProductModel(productId, 365);
      setTraining({
        status: 'success',
        message: `Product #${productId} trained successfully.`,
        results: result
      });
      onRefresh();
    } catch (error: any) {
      setTraining({
        status: 'error',
        message: error.message || `Training failed for product #${productId}. Admin access required.`
      });
    }
  };

  if (!models || models.models.length === 0) {
    return (
      <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-8 text-center">
        <Target size={48} className="mx-auto text-slate-500" />
        <p className="mt-4 text-lg text-slate-300">No trained models found</p>
        <p className="mt-2 text-sm text-slate-500">
          Train models using the button below or ensure products have sufficient sales history (14+ days).
        </p>
        <div className="mt-4 flex flex-col sm:flex-row gap-3 justify-center">
          <button
            onClick={handleTrainAll}
            disabled={training.status === 'training'}
            className="rounded-lg border border-violet-500/30 bg-violet-500/10 px-4 py-2 text-violet-300 hover:bg-violet-500/20 transition disabled:opacity-50"
          >
            {training.status === 'training' ? (
              <>
                <RefreshCw size={16} className="inline animate-spin mr-2" />
                Training...
              </>
            ) : (
              'Train models for all products'
            )}
          </button>
        </div>

        {training.status !== 'idle' && (
          <div className={`mt-4 p-4 rounded-xl text-sm ${
            training.status === 'success'
              ? 'bg-emerald-500/10 border border-emerald-500/20 text-emerald-300'
              : training.status === 'error'
              ? 'bg-red-500/10 border border-red-500/20 text-red-300'
              : 'bg-violet-500/10 border border-violet-500/20 text-violet-300'
          }`}>
            {training.message}
            {training.results && (
              <details className="mt-2 text-left text-xs">
                <summary className="cursor-pointer">View details</summary>
                <pre className="mt-2 p-2 bg-black/30 rounded overflow-x-auto">
                  {JSON.stringify(training.results, null, 2)}
                </pre>
              </details>
            )}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Header with training actions */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h4 className="font-semibold flex items-center gap-2">
            <Target size={18} className="text-violet-400" />
            Trained Models ({models.models.length})
          </h4>
          <p className="mt-1 text-sm text-slate-400">
            Click on a model card to retrain individual product
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={handleTrainAll}
            disabled={training.status === 'training'}
            className="rounded-lg border border-violet-500/30 bg-violet-500/10 px-4 py-2 text-violet-300 hover:bg-violet-500/20 transition disabled:opacity-50"
          >
            {training.status === 'training' ? (
              <>
                <RefreshCw size={16} className="inline animate-spin mr-2" />
                Training...
              </>
            ) : (
              <>
                <Brain size={16} className="inline mr-2" />
                Retrain All
              </>
            )}
          </button>
        </div>
      </div>

      {/* Training status banner */}
      {training.status !== 'idle' && (
        <div className={`rounded-xl p-4 ${
          training.status === 'success'
            ? 'bg-emerald-500/10 border border-emerald-500/20 text-emerald-300'
            : training.status === 'error'
            ? 'bg-red-500/10 border border-red-500/20 text-red-300'
            : 'bg-violet-500/10 border border-violet-500/20 text-violet-300'
        }`}>
          <div className="flex items-center justify-between">
            <div>
              <p className="font-medium">
                {training.status === 'training' ? 'Training in progress...' :
                 training.status === 'success' ? 'Training successful!' : 'Training failed'}
              </p>
              <p className="text-sm mt-1">{training.message}</p>
            </div>
            {training.status !== 'training' && (
              <button
                onClick={() => setTraining({ status: 'idle', message: '' })}
                className="text-xs underline hover:no-underline"
              >
                Dismiss
              </button>
            )}
          </div>
          {training.results && (
            <details className="mt-3 text-left text-xs">
              <summary className="cursor-pointer opacity-80 hover:opacity-100">View training details</summary>
              <pre className="mt-2 p-2 bg-black/30 rounded overflow-x-auto max-h-40 overflow-y-auto">
                {JSON.stringify(training.results, null, 2)}
              </pre>
            </details>
          )}
        </div>
      )}

      {/* Models Overview */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
        {models.models.map((model) => (
          <ModelCard
            key={`${model.product_id}-${model.model_name}`}
            model={model}
            onRetrain={() => handleTrainProduct(model.product_id)}
            disabled={training.status === 'training'}
          />
        ))}
      </div>

      {/* Model Comparison */}
      {models.models.length > 1 && (
        <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-5">
          <h4 className="font-semibold flex items-center gap-2">
            <Target size={18} className="text-violet-400" />
            Model Performance Comparison
          </h4>
          <p className="mt-1 text-sm text-slate-400">
            Cross-validation scores (lower is better for MAE/RMSE/WAPE)
          </p>

          <div className="mt-5 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-white/10 text-slate-400">
                  <th className="text-left p-3">Model</th>
                  <th className="text-right p-3">MAE</th>
                  <th className="text-right p-3">RMSE</th>
                  <th className="text-right p-3">WAPE</th>
                  <th className="text-right p-3">MAPE</th>
                  <th className="text-right p-3">SMAPE</th>
                  <th className="text-center p-3">Train Size</th>
                  <th className="text-center p-3">Test Size</th>
                </tr>
              </thead>
              <tbody>
                {models.models.map((model) => (
                  <tr key={`${model.product_id}-${model.model_name}`} className="border-b border-white/5 hover:bg-white/[0.02]">
                    <td className="p-3 font-medium">
                      {model.model_name} <span className="text-xs text-slate-500 ml-2">(Product #{model.product_id})</span>
                    </td>
                    <td className="p-3 text-right font-mono">{model.test_metrics.mae?.toFixed(4) || "N/A"}</td>
                    <td className="p-3 text-right font-mono">{model.test_metrics.rmse?.toFixed(4) || "N/A"}</td>
                    <td className="p-3 text-right font-mono">{model.test_metrics.wape?.toFixed(4) || "N/A"}</td>
                    <td className="p-3 text-right font-mono">{model.test_metrics.mape?.toFixed(4) || "N/A"}</td>
                    <td className="p-3 text-right font-mono">{model.test_metrics.smape?.toFixed(4) || "N/A"}</td>
                    <td className="p-3 text-center font-mono text-slate-400">{model.train_size}</td>
                    <td className="p-3 text-center font-mono text-slate-400">{model.test_size}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

function ModelCard({
  model,
  onRetrain,
  disabled = false,
}: {
  model: ModelInfo;
  onRetrain?: () => void;
  disabled?: boolean;
}) {
  const wape = model.test_metrics.wape || 0;
  const confidence = wape < 0.1 ? "high" : wape < 0.2 ? "medium" : wape < 0.5 ? "low" : "poor";

  const confidenceColors: Record<string, string> = {
    high: "text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
    medium: "text-yellow-400 bg-yellow-500/10 border-yellow-500/20",
    low: "text-orange-400 bg-orange-500/10 border-orange-500/20",
    poor: "text-red-400 bg-red-500/10 border-red-500/20",
  };

  return (
    <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-5">
      <div className="flex items-start justify-between">
        <div>
          <h4 className="font-semibold">{model.model_name}</h4>
          <p className="text-xs text-slate-500">Product #{model.product_id}</p>
        </div>
        <span className={`rounded-full px-3 py-1 text-xs font-semibold ${confidenceColors[confidence]}`}>
          {confidence.toUpperCase()}
        </span>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-3">
        <ModelMetric label="MAE" value={model.test_metrics.mae?.toFixed(4) || "N/A"} />
        <ModelMetric label="RMSE" value={model.test_metrics.rmse?.toFixed(4) || "N/A"} />
        <ModelMetric label="WAPE" value={model.test_metrics.wape?.toFixed(4) || "N/A"} />
        <ModelMetric label="MAPE" value={model.test_metrics.mape?.toFixed(4) || "N/A"} />
        <ModelMetric label="Train" value={String(model.train_size)} />
        <ModelMetric label="Test" value={String(model.test_size)} />
      </div>

      <div className="mt-4 pt-4 border-t border-white/10 flex items-center justify-between">
        <p className="text-xs text-slate-500">Saved: {new Date(model.saved_at).toLocaleString()}</p>
        {onRetrain && (
          <button
            onClick={onRetrain}
            disabled={disabled}
            className="rounded-lg border border-violet-500/30 bg-violet-500/10 px-3 py-1.5 text-xs text-violet-300 hover:bg-violet-500/20 transition disabled:opacity-50"
            title="Retrain this product's model"
          >
            <RefreshCw size={12} className={disabled ? "inline animate-spin mr-1" : "inline mr-1"} />
            Retrain
          </button>
        )}
      </div>
    </div>
  );
}

function ModelMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-white/5 bg-white/[0.02] p-3">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="mt-1 font-mono text-lg font-semibold text-slate-200">{value}</p>
    </div>
  );
}