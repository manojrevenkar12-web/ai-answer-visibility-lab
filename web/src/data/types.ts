export interface Metrics {
  vis_mae_pts: number;
  vis_bias_pts: number;
  ci_coverage: number;
  alert_precision: number;
  alert_recall: number;
  cause_accuracy: number;
  false_alerts_per_week: number;
  lift_rmse_pts: number | null;
  lift_missing: number;
  lift_right_call: number;
  placebo_false_positive: number | null;
  topic_ndcg5: number;
  calls_per_week: number;
  usd_per_month: number;
}
export interface AlertRow { engine: number; week: number; brand: number; delta: number; cause: string }
export interface LiftRow { topic: number; day: number; estimate: number | null; lo: number | null; hi: number | null; placebo: boolean; confounded: boolean; truth: number }
export interface DesignSeries { est: number[][]; se: number[][]; alerts: AlertRow[]; lifts: LiftRow[] }
export interface Report {
  summary: Record<string, Metrics>;
  claims: { id: string; text: string; held: boolean; observed: number }[];
  seed: number;
  series: {
    naive_tracker: DesignSeries;
    platform: DesignSeries;
    truth: number[][];
    updates: number[][];
    engines: string[];
    topics: string[];
    client: string;
  };
}
