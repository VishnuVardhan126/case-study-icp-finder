// Shape of results.json (built by results.py: build_payload). Every number in it was
// counted by code in analysis.py; the site only draws it.

export type Example = { customer: string; competitor: string; url: string };

export type CountRow = {
  value: string;
  count: number;
  pct: number;
  label: string; // "26 of 88 (30%)"
  weak: boolean;
  examples?: Example[];
};

export type CountTable = { n: number; unknown: number; rows: CountRow[] };

export type Section = { key: string; title: string; shows: string; means: string };

export type Top = { value: string; count: number; label: string; weak: boolean; tied?: number } | null;

export type SwitchStory = {
  from_you: boolean;
  customer: string;
  won_by: string;
  switched_from: string;
  matched: string;
  industry: string;
  size: string;
  region: string;
  url: string;
};

export type CaseRow = {
  competitor: string;
  customer_name: string;
  industry_category: string;
  size_group: string;
  size_source: string;
  region: string;
  buyer_job_title: string;
  buyer_department: string;
  problem_theme: string;
  trigger_theme: string;
  previous_tool: string;
  url: string;
  urls: string[];
};

export type SizeGroup = { known: number; known_label: string; rows: CountRow[] };

export type Results = {
  version: number;
  company: string;
  about: string;
  website: string;
  made_at: string;
  competitors: string[];
  per_competitor: Record<string, number>;
  n: number;
  blocked: { competitor: string; notes: string }[];
  sampling: { competitor: string; status: string; found: number; used: number; how: string }[];
  keywords: string[];
  size_known: { count: number; n: number; label: string; enough_for_strong_advice: boolean; rule: string };
  summary: string[];
  sections: Section[];
  tables: Record<
    | "industry"
    | "region"
    | "department"
    | "seniority"
    | "job_titles"
    | "problem_theme"
    | "trigger_theme"
    | "metric_types"
    | "previous_tool",
    CountTable
  >;
  theme_descriptions: { problem?: Record<string, string>; trigger?: Record<string, string> };
  size: { n: number; unknown: number; unknown_label: string; bands: SizeGroup; labels: SizeGroup };
  industry_by_competitor: { rows: string[]; cols: string[]; counts: number[][]; col_n: Record<string, number> };
  department_by_competitor: { rows: string[]; cols: string[]; counts: number[][]; col_n: Record<string, number> };
  competitor_tops: Record<
    string,
    { n: number; industry: Top; department: Top; region: Top; size: Top; size_known: string; metric_type: Top }
  >;
  strongest_metrics: Record<string, { metric: string; customer: string; competitor: string; url: string }[]>;
  gaps: {
    industries: { value: string; count: number; label: string }[];
    regions: { value: string; count: number; label: string }[];
    not_seen_industries: string[];
    not_seen_regions: string[];
  };
  weak_min: number;
  switch: SwitchStory[];
  rows: CaseRow[];
  confidence: { points: string[]; technical_md: string; fixed: string[]; flagged: string[] };
  downloads: { file: string; label: string; desc: string; url: string }[];
};
