"use client";

import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, RefreshCw } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { PageHeading } from "@/components/page-heading";
import { buildMetricTrend } from "@/lib/metric-trend.mjs";
import {
  ApiError,
  getInfrastructureAssetMetrics,
  getOrganizationInfrastructureAssets,
  getOrganizations,
  type InfrastructureMetric,
} from "@/lib/api";

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return "Votre session a expiré. Reconnectez-vous.";
    if (error.status === 403) return "Votre rôle ne permet pas de lire les métriques de cet actif.";
    if (error.status === 404) return "Organisation ou actif introuvable.";
    if (error.status === 422) return error.message;
    return error.message;
  }
  return "Une erreur inattendue empêche de communiquer avec l’API.";
}

function formatTimestamp(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("fr-FR", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function formatMetricValue(value: string | number): string {
  return String(value).replace(".", ",");
}

function sourceLabel(source: InfrastructureMetric["ingestion_source"]): string {
  return source === "agent_api" ? "Agent" : "Opérateur";
}

function MetricError({ error }: { error: unknown }) {
  return (
    <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
      {errorMessage(error)}
    </p>
  );
}

export default function InfrastructureMetricsPage() {
  const [selectedOrganizationId, setSelectedOrganizationId] = useState("");
  const [selectedAssetId, setSelectedAssetId] = useState("");
  const [metricNameDraft, setMetricNameDraft] = useState("");
  const [metricName, setMetricName] = useState("");
  const [limit, setLimit] = useState("100");

  const organizations = useQuery({
    queryKey: ["organizations"],
    queryFn: getOrganizations,
    retry: false,
    staleTime: 30_000,
  });
  const organizationId =
    selectedOrganizationId || organizations.data?.[0]?.id || "";

  const assets = useQuery({
    queryKey: ["infrastructure-assets", organizationId],
    queryFn: () =>
      getOrganizationInfrastructureAssets(organizationId, { limit: 100 }),
    enabled: Boolean(organizationId),
    retry: false,
    staleTime: 15_000,
  });
  const assetId =
    assets.data?.some((asset) => asset.id === selectedAssetId)
      ? selectedAssetId
      : assets.data?.[0]?.id || "";

  const metrics = useQuery({
    queryKey: ["infrastructure-metrics", organizationId, assetId, metricName, limit],
    queryFn: () =>
      getInfrastructureAssetMetrics(organizationId, assetId, {
        metric_name: metricName || undefined,
        limit: Number(limit),
      }),
    enabled: Boolean(organizationId && assetId),
    retry: false,
    staleTime: 15_000,
  });

  function applyFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMetricName(metricNameDraft.trim().toLowerCase());
  }

  const selectedAsset = assets.data?.find((asset) => asset.id === assetId);

  const metricTrend = metrics.isSuccess
    ? buildMetricTrend(metrics.data)
    : null;
  const metricTrendMessage =
    metricTrend?.status === "mixed-metric"
      ? "Plusieurs métriques sont présentes. Filtrez sur un nom de métrique pour comparer une série homogène."
      : metricTrend?.status === "mixed-unit"
        ? "Les échantillons utilisent des unités différentes. La tendance est masquée pour éviter une comparaison trompeuse."
        : "Au moins deux échantillons numériques avec un horodatage valide sont nécessaires pour tracer une tendance.";

  return (
    <AppShell>
      <PageHeading
        eyebrow="SUPERVISION · HISTORIQUE"
        title="Métriques d’infrastructure"
        description="Consultez les échantillons persistés pour un actif et une organisation accessibles à votre session."
      />

      <section className="mb-6 rounded-xl border border-blue-200 bg-blue-50 p-4">
        <div className="flex items-start gap-3">
          <Activity aria-hidden="true" className="mt-0.5 h-5 w-5 shrink-0 text-blue-700" />
          <div>
            <h2 className="text-sm font-semibold text-blue-950">
              Données issues des API authentifiées
            </h2>
            <p className="mt-1 text-sm leading-6 text-blue-900">
              Cette page affiche les échantillons persistés par l’API opérateur authentifiée
              ou l’ingestion agent enrôlée. Le collecteur Linux transmet les métriques
              de l’hôte où il s’exécute ; il ne découvre pas Proxmox, les VM ou les
              conteneurs. La page ne lance pas elle-même de collecte et ne fournit
              pas encore d’alertes, d’incidents ou de rafraîchissement temps réel.
            </p>
          </div>
        </div>
      </section>

      <section className="mb-6 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="grid gap-4 md:grid-cols-2">
          <label className="block text-sm font-medium text-slate-700">
            Organisation
            <select
              aria-label="Organisation"
              value={organizationId}
              onChange={(event) => {
                setSelectedOrganizationId(event.target.value);
                setSelectedAssetId("");
              }}
              disabled={organizations.isLoading || !organizations.data?.length}
              className="mt-2 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm disabled:bg-slate-100"
            >
              {(organizations.data ?? []).map((organization) => (
                <option key={organization.id} value={organization.id}>
                  {organization.name}
                </option>
              ))}
            </select>
          </label>

          <label className="block text-sm font-medium text-slate-700">
            Actif d’infrastructure
            <select
              aria-label="Actif d’infrastructure"
              value={assetId}
              onChange={(event) => setSelectedAssetId(event.target.value)}
              disabled={assets.isLoading || !assets.data?.length}
              className="mt-2 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm disabled:bg-slate-100"
            >
              {(assets.data ?? []).map((asset) => (
                <option key={asset.id} value={asset.id}>
                  {asset.name}
                </option>
              ))}
            </select>
          </label>
        </div>

        <form onSubmit={applyFilters} className="mt-4 flex flex-wrap items-end gap-3">
          <label className="min-w-48 flex-1 text-sm font-medium text-slate-700">
            Nom de métrique (facultatif)
            <input
              value={metricNameDraft}
              onChange={(event) => setMetricNameDraft(event.target.value)}
              placeholder="cpu.utilization"
              className="mt-2 w-full rounded-lg border border-slate-300 px-3 py-2.5 text-sm"
            />
          </label>
          <label className="text-sm font-medium text-slate-700">
            Échantillons
            <select
              value={limit}
              onChange={(event) => setLimit(event.target.value)}
              className="mt-2 rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
            >
              <option value="50">50</option>
              <option value="100">100</option>
              <option value="250">250</option>
              <option value="500">500</option>
            </select>
          </label>
          <button
            type="submit"
            disabled={!assetId}
            className="rounded-lg bg-navy-900 px-4 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50"
          >
            Appliquer
          </button>
          <button
            type="button"
            onClick={() => {
              setMetricNameDraft("");
              setMetricName("");
            }}
            className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-700"
          >
            Réinitialiser
          </button>
          <button
            type="button"
            onClick={() => {
              void metrics.refetch();
            }}
            disabled={!assetId || metrics.isFetching}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RefreshCw aria-hidden="true" className={`h-4 w-4 ${metrics.isFetching ? "animate-spin" : ""}`} />
            Actualiser
          </button>
        </form>
      </section>

      {organizations.isLoading && (
        <p role="status" className="rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-500">
          Chargement des organisations…
        </p>
      )}
      {organizations.isError && <MetricError error={organizations.error} />}
      {organizations.isSuccess && organizations.data.length === 0 && (
        <p className="rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-600">
          Aucune organisation accessible avec cette session.
        </p>
      )}
      {assets.isLoading && (
        <p role="status" className="rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-500">
          Chargement des actifs…
        </p>
      )}
      {assets.isError && <MetricError error={assets.error} />}
      {assets.isSuccess && assets.data.length === 0 && (
        <p className="rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-600">
          Aucun actif enregistré dans cette organisation. Ajoutez d’abord un actif dans la page Infrastructure.
        </p>
      )}

      {assetId && (
        <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
            <div>
              <h2 className="font-semibold text-slate-900">
                {selectedAsset?.name ?? "Historique des mesures"}
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                {metrics.data?.length ?? 0} échantillon(s) retourné(s) · lecture seule
              </p>
            </div>
            <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-600">
              {selectedAsset?.asset_type ?? "Actif"}
            </span>
          </div>

          {metrics.isLoading && (
            <p role="status" className="p-6 text-sm text-slate-500">
              Chargement des métriques…
            </p>
          )}
          {metrics.isError && <div className="p-5"><MetricError error={metrics.error} /></div>}
          {metrics.isSuccess && metrics.data.length === 0 && (
            <div className="p-8 text-center">
              <Activity aria-hidden="true" className="mx-auto h-8 w-8 text-slate-300" />
              <p className="mt-3 text-sm font-semibold text-slate-800">
                Aucun échantillon pour ces filtres
              </p>
              <p className="mt-1 text-sm text-slate-500">
                Les mesures apparaîtront après une soumission via l’API opérateur ou un agent Linux enrôlé.
                Le collecteur n’est pas démarré par Compose ; son installation systemd est documentée.
              </p>
            </div>
          )}
          {metrics.isSuccess && metrics.data.length > 0 && (
            <div className="border-b border-slate-200 px-5 py-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">
                    Tendance des mesures persistées
                  </h3>
                  <p className="mt-1 text-xs text-slate-500">
                    Série chronologique issue de l’API · 60 échantillons numériques maximum
                  </p>
                </div>
                {metricTrend?.status === "ready" && (
                  <div className="flex flex-wrap gap-3 text-xs tabular-nums text-slate-600">
                    <span>
                      Min. : {formatMetricValue(metricTrend.min)}
                      {metricTrend.unit ? ` ${metricTrend.unit}` : ""}
                    </span>
                    <span>
                      Max. : {formatMetricValue(metricTrend.max)}
                      {metricTrend.unit ? ` ${metricTrend.unit}` : ""}
                    </span>
                  </div>
                )}
              </div>

              {metricTrend?.status === "ready" ? (
                <>
                  <svg
                    role="img"
                    aria-label={`Évolution de ${metricTrend.metricName} sur ${metricTrend.count} échantillons`}
                    viewBox={`0 0 ${metricTrend.width} ${metricTrend.height}`}
                    preserveAspectRatio="none"
                    className="mt-4 h-52 w-full"
                  >
                    <title>Évolution de {metricTrend.metricName}</title>
                    <desc>
                      {metricTrend.count} valeurs numériques persistées, triées par horodatage source.
                    </desc>
                    {[
                      metricTrend.padding,
                      metricTrend.height / 2,
                      metricTrend.height - metricTrend.padding,
                    ].map((y) => (
                      <line
                        key={y}
                        x1={metricTrend.padding}
                        x2={metricTrend.width - metricTrend.padding}
                        y1={y}
                        y2={y}
                        stroke="#e2e8f0"
                        strokeDasharray="4 5"
                      />
                    ))}
                    <polyline
                      fill="none"
                      stroke="#1d4ed8"
                      strokeWidth="3"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      points={metricTrend.points
                        .map((point) => `${point.x},${point.y}`)
                        .join(" ")}
                    />
                    {metricTrend.points.map((point) => (
                      <circle
                        key={point.id}
                        cx={point.x}
                        cy={point.y}
                        r="3"
                        fill="#1d4ed8"
                        stroke="#ffffff"
                        strokeWidth="1.5"
                      />
                    ))}
                  </svg>
                  <div className="mt-2 flex justify-between gap-3 text-xs text-slate-500">
                    <span>{formatTimestamp(metricTrend.points[0].recordedAt)}</span>
                    <span>
                      {formatTimestamp(
                        metricTrend.points[metricTrend.points.length - 1].recordedAt,
                      )}
                    </span>
                  </div>
                </>
              ) : (
                <p role="status" className="mt-4 rounded-lg bg-slate-50 p-3 text-sm text-slate-600">
                  {metricTrendMessage}
                </p>
              )}
            </div>
          )}
          {metrics.isSuccess && metrics.data.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    <th scope="col" className="px-5 py-3">Métrique</th>
                    <th scope="col" className="px-5 py-3">Valeur</th>
                    <th scope="col" className="px-5 py-3">Source</th>
                    <th scope="col" className="px-5 py-3">Horodatage source</th>
                    <th scope="col" className="px-5 py-3">Reçue par l’API</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {metrics.data.map((metric) => (
                    <tr key={metric.id}>
                      <td className="px-5 py-4 font-medium text-slate-800">{metric.metric_name}</td>
                      <td className="px-5 py-4 tabular-nums text-slate-900">
                        {formatMetricValue(metric.metric_value)}
                        {metric.unit ? ` ${metric.unit}` : ""}
                      </td>
                      <td className="px-5 py-4">
                        <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-700">
                          {sourceLabel(metric.ingestion_source)}
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-5 py-4 text-slate-600">
                        {formatTimestamp(metric.recorded_at)}
                      </td>
                      <td className="whitespace-nowrap px-5 py-4 text-slate-600">
                        {formatTimestamp(metric.received_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      <p className="mt-5 text-xs leading-5 text-slate-500">
        Les valeurs affichées sont les échantillons persistés retournés par l’API,
        pas une mesure instantanée de l’état de l’actif. Les droits
        infrastructure.read et l’isolation par organisation restent appliqués côté serveur.
      </p>
    </AppShell>
  );
}
