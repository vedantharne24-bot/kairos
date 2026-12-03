// Types mirror the FastAPI response schemas (see backend/app/schemas).

export type Role = "student" | "faculty" | "admin";
export type RiskLevel = "low" | "medium" | "high";
export type Severity = "info" | "warning" | "critical";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  referral_code: string;
  created_at: string;
  needs_onboarding: boolean;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface ClassSection {
  id: number;
  code: string;
  name: string;
  program: string;
  semester: number;
  year_of_study: number;
  academic_year: string;
  institution: string | null;
}

export interface CurriculumSubject {
  subject_id: number;
  code: string;
  name: string;
  category: string;
  credits: number;
  has_lab: boolean;
  is_elective: boolean;
  exam_date: string | null;
  enrolled?: boolean;
}

export interface PreviousPerformance {
  id: number;
  semester: number;
  sgpa: number | null;
  percentage: number | null;
  backlogs: number;
  source?: DataSource;
}

/** Where a record came from: typed into Kairos, or synced from the college ERP. */
export type DataSource = "manual" | "college";

export interface CollegeLink {
  enabled: boolean;
  linked: boolean;
  prn: string | null;
  linked_at: string | null;
  synced_at: string | null;
}

export interface Profile {
  full_name: string;
  email: string;
  class_section: ClassSection | null;
  roll_number: string | null;
  program: string;
  year_of_study: number | null;
  semester: number | null;
  target_score: number;
  weekly_study_hours_available: number;
  study_days: string[];
  session_minutes: number;
  share_with_faculty: boolean;
  notify_email: boolean;
  notify_whatsapp: boolean;
  phone: string | null;
  onboarding_step: number;
  onboarding_completed_at: string | null;
  previous_performance: PreviousPerformance[];
  referral_code: string;
  referrals: number;
  college: CollegeLink;
}

export interface Subject {
  id: number;
  code: string;
  name: string;
  category: string;
  credits: number;
  has_lab: boolean;
  internal_max?: number;
  lab_max?: number | null;
  lectures_per_week?: number;
}

export interface Topic {
  id: number;
  name: string;
  unit_no: number;
  weightage_pct: number;
  confidence: number | null;
  /** "self" = the student's rating; "college" = derived from graded Assignment Portal work on that unit. */
  confidence_source?: "self" | "college" | null;
}

export interface AssessmentSummary {
  title: string;
  component: string;
  pct: number;
  assessed_on: string;
}

export interface Features {
  internal_pct: number | null;
  internal_trend: number | null;
  attendance_pct: number | null;
  assignment_completion_pct: number | null;
  study_hours_per_week: number | null;
  previous_sem_pct: number | null;
  prerequisite_pct: number | null;
  lab_pct: number | null;
  subject_category: string;
}

export interface SubjectData {
  subject: Subject;
  exam_date: string | null;
  planned_lectures: number | null;
  self_reported_weekly_hours: number | null;
  prerequisite_pct: number | null;
  features: Partial<Features>;
  attendance: { attended: number; held: number } | null;
  assignments: { completed: number; total: number } | null;
  assessments: AssessmentSummary[];
  study_source: string | null;
  study_minutes_last_7d: number;
  completeness: number;
  counts: { assessments: number; study_logs: number };
  topics: Topic[];
  source?: DataSource;
}

export interface Assessment {
  id: number;
  component: "unit_test" | "mid_sem" | "quiz" | "lab" | "other";
  title: string;
  marks_obtained: number;
  max_marks: number;
  assessed_on: string;
  source?: DataSource;
}

export interface AttendanceRecord {
  id: number;
  lectures_attended: number;
  lectures_held: number;
  recorded_on: string;
  source?: DataSource;
}

export interface AssignmentRecord {
  id: number;
  completed_assignments: number;
  total_assignments: number;
  recorded_on: string;
}

export interface StudyLog {
  id: number;
  studied_on: string;
  minutes: number;
  source: string;
  topic_id: number | null;
  note: string;
  created_at: string;
}

export interface Recalculation {
  triggered: boolean;
  prediction_id: number | null;
  changes: string[];
}

export interface Mutation<T> {
  item: T;
  recalculation: Recalculation;
}

export interface Factor {
  feature: string;
  label: string;
  value: number | null;
  display_value: string;
  contribution: number;
  direction: "positive" | "negative" | "neutral";
  actionable: boolean;
  sentence: string;
}

export interface OverallFactor {
  feature: string;
  label: string;
  contribution: number;
  direction: "positive" | "negative" | "neutral";
  sentence: string;
  most_affected_subject: string | null;
}

export interface Flag {
  code: string;
  severity: Severity;
  label: string;
  detail: string;
}

export interface SubjectMetrics {
  internal_pct: number | null;
  internal_trend: number | null;
  attendance_pct: number | null;
  lectures_attended: number | null;
  lectures_held: number | null;
  assignment_completion_pct: number | null;
  assignments_completed: number | null;
  assignments_total: number | null;
  study_hours_per_week: number | null;
  study_source: string | null;
  lab_pct: number | null;
  previous_sem_pct: number | null;
  prerequisite_pct: number | null;
  days_to_exam: number | null;
  remaining_lectures: number | null;
  assessments_count: number;
}

export interface SubjectPrediction {
  subject: Subject;
  predicted_score: number;
  interval_low: number;
  interval_high: number;
  pass_probability: number;
  risk_level: RiskLevel;
  priority_score: number;
  priority_rank: number;
  change: number | null;
  previous_risk_level: RiskLevel | null;
  data_completeness: number;
  metrics: SubjectMetrics;
  flags: Flag[];
  exam_date: string | null;
  explanation: { base_value: number; factors: Factor[] } | null;
}

export interface Prediction {
  id: number;
  created_at: string;
  trigger: string;
  model_version: string;
  overall: {
    score: number;
    interval_low: number;
    interval_high: number;
    pass_probability: number;
    risk_level: RiskLevel;
    reliability: "high" | "moderate" | "low";
    data_completeness: number;
    base_value: number | null;
    target_score: number;
  };
  change: {
    previous_id: number;
    previous_score: number;
    delta: number;
    previous_risk_level: RiskLevel;
    previous_created_at: string;
  } | null;
  summary: string;
  factors: OverallFactor[];
  subjects: SubjectPrediction[];
  weak_subject_ids: number[];
  strong_subject_ids: number[];
  disclaimer: string;
}

export interface HistoryPoint {
  id: number;
  created_at: string;
  trigger: string;
  overall_score: number;
  interval_low: number;
  interval_high: number;
  pass_probability: number;
  risk_level: RiskLevel;
  subjects: { subject_id: number; code: string; name: string; predicted_score: number; risk_level: RiskLevel }[];
}

export interface Recommendation {
  id: number;
  subject_id: number | null;
  subject_name: string | null;
  rec_type: string;
  title: string;
  rationale: string;
  steps: string[];
  estimated_impact: number | null;
  priority: number;
  effort_minutes_per_week: number | null;
  status: "active" | "completed" | "dismissed" | "expired";
  helpful: boolean | null;
  created_at: string;
}

export type TaskStatus = "pending" | "completed" | "skipped";
export type TaskType = "learn" | "revise" | "practice" | "mock_test" | "assignment" | "custom";

export interface PlanTask {
  id: number;
  subject_id: number;
  subject_name: string;
  subject_code: string;
  topic_id: number | null;
  topic_name: string | null;
  title: string;
  task_type: TaskType;
  scheduled_date: string;
  duration_minutes: number;
  status: TaskStatus;
  completed_at: string | null;
  position: number;
  is_custom: boolean;
  rationale: string;
}

export interface PlanProgress {
  tasks_total: number;
  tasks_completed: number;
  minutes_planned: number;
  minutes_completed: number;
  completion_pct: number;
  by_subject: { subject: string; planned: number; completed: number }[];
}

export interface StudyPlan {
  id: number;
  week_start: string;
  week_end: string;
  total_planned_minutes: number;
  generated_at: string;
  prediction_id: number | null;
  is_stale: boolean;
  config: { budget_minutes?: number; session_minutes?: number; study_days?: string[] };
  tasks: PlanTask[];
  progress: PlanProgress;
}

export interface Alert {
  id: number;
  alert_type: string;
  severity: Severity;
  title: string;
  message: string;
  subject_id: number | null;
  subject_name: string | null;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
  details: Record<string, unknown>;
  channels: string[];
}

export interface ReportSummary {
  id: number;
  week_start: string;
  week_end: string;
  generated_at: string;
  overall_score: number | null;
  change: number | null;
  risk_level: RiskLevel | null;
}

export interface ReportContent {
  period: { start: string; end: string };
  prediction: {
    id: number;
    overall_score: number;
    interval_low: number;
    interval_high: number;
    pass_probability: number;
    risk_level: RiskLevel;
    created_at: string;
    previous_score: number | null;
    previous_risk_level: RiskLevel | null;
    change: number | null;
  };
  subjects: {
    subject_id: number;
    code: string;
    name: string;
    predicted_score: number;
    change: number | null;
    risk_level: RiskLevel;
    previous_risk_level: RiskLevel | null;
    pass_probability: number;
    attendance_pct: number | null;
    internal_pct: number | null;
    assignment_completion_pct: number | null;
    study_hours_per_week: number | null;
  }[];
  weak_subjects: string[];
  strong_subjects: string[];
  attendance_avg: number | null;
  attendance_threshold: number;
  assignment_completion_avg: number | null;
  study: {
    logged_minutes: number;
    logged_by_subject: { subject: string; minutes: number }[];
    planned_minutes: number;
    completed_minutes: number;
    plan_completion_pct: number | null;
    hours_per_week_avg: number | null;
  };
  recommendations: { title: string; subject: string | null; estimated_impact: number | null; priority: number }[];
  alerts: { total: number; by_severity: Record<string, number>; items: { title: string; severity: Severity; created_at: string }[] };
  achievements: { title: string; description: string }[];
  highlights: string[];
  disclaimer: string;
}

export interface Report {
  id: number;
  week_start: string;
  week_end: string;
  generated_at: string;
  content: ReportContent;
}

export interface Dashboard {
  student: {
    name: string;
    first_name: string;
    class_section: ClassSection | null;
    target_score: number;
    weekly_hours_available: number;
    onboarding_completed: boolean;
  };
  prediction: Prediction | null;
  history: HistoryPoint[];
  recommendations: Recommendation[];
  plan: {
    id: number;
    week_start: string;
    week_end: string;
    progress: PlanProgress;
    today: PlanTask[];
    is_stale: boolean;
  } | null;
  alerts: { unread: number; latest: Alert[] };
  report: { id: number; week_start: string; week_end: string; generated_at: string; highlights: string[] } | null;
  upcoming_exams: { subject_id: number; subject: string; code: string; exam_date: string; days_left: number }[];
  badges: number;
  today: string;
}

export interface Achievement {
  code: string;
  title: string;
  description: string;
  awarded_at?: string;
}

export interface Progress {
  history: HistoryPoint[];
  study_minutes_by_week: { week_start: string; minutes: number }[];
  plans: (PlanProgress & { id: number; week_start: string; week_end: string; status: string })[];
  achievements: Achievement[];
  locked_achievements: Achievement[];
  exam_outcomes: {
    subject_id: number;
    subject: string;
    exam_date: string | null;
    exam_passed: boolean;
    predicted_score: number | null;
    actual_score: number | null;
  }[];
}

export interface WhatIfResult {
  subject_id: number;
  inputs: Record<string, number | null>;
  scenario_inputs: Record<string, number | null>;
  baseline: { predicted_score: number; interval_low: number; interval_high: number; pass_probability: number; risk_level: RiskLevel };
  scenario: { predicted_score: number; interval_low: number; interval_high: number; pass_probability: number; risk_level: RiskLevel };
  delta: number;
  note: string;
}

export interface DemoPrediction {
  predicted_score: number;
  interval_low: number;
  interval_high: number;
  pass_probability: number;
  risk_level: RiskLevel;
  base_value: number | null;
  factors: Factor[];
  model_version: string;
  disclaimer: string;
}

// ---- faculty ----
export interface FacultyClass {
  id: number;
  code: string;
  name: string;
  program: string;
  semester: number;
  academic_year: string;
  roles: string[];
  subjects: { id: number; code: string; name: string }[];
  student_count: number;
}

export interface RiskDistribution {
  low: number;
  medium: number;
  high: number;
}

export interface ClassOverview {
  total_students: number;
  students_with_prediction: number;
  students_in_view: number;
  average_predicted_score: number | null;
  average_pass_probability: number | null;
  average_attendance: number | null;
  average_assignment_completion: number | null;
  average_internal: number | null;
  average_study_hours: number | null;
  risk_distribution: RiskDistribution;
  last_updated: string | null;
}

export interface SubjectAnalytics {
  subject_id: number;
  code: string;
  name: string;
  category: string;
  students: number;
  average_predicted_score: number | null;
  average_pass_probability: number | null;
  average_attendance: number | null;
  average_internal: number | null;
  average_assignment_completion: number | null;
  average_study_hours: number | null;
  risk_distribution: RiskDistribution;
  high_risk_share: number;
  exam_date: string | null;
}

export interface TrendPoint {
  week_ending: string;
  students: number;
  average_predicted_score: number | null;
  average_attendance: number | null;
  average_assignment_completion: number | null;
  average_internal: number | null;
  average_study_hours: number | null;
  risk_distribution: RiskDistribution;
}

export interface AttentionItem {
  student_id: number;
  name: string;
  roll_number: string | null;
  predicted_score: number;
  risk_level: RiskLevel;
  change_14d: number | null;
  attendance_avg: number | null;
  weakest_subject: { name: string; code: string; predicted_score: number; risk_level: RiskLevel };
  reasons: string[];
  details_shared: boolean;
  updated_at: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface DistributionPoint {
  attendance: number;
  predicted_score: number;
  study_hours: number | null;
  risk_level: RiskLevel;
}

export interface StudentDetail {
  student_id: number;
  name: string;
  roll_number: string | null;
  class_code: string | null;
  latest: {
    created_at: string;
    overall_score: number;
    risk_level: RiskLevel;
    pass_probability: number;
    subjects: {
      name: string;
      code: string;
      predicted_score: number;
      risk_level: RiskLevel;
      attendance_pct: number | null;
      internal_pct: number | null;
      assignment_completion_pct: number | null;
      flags: { label: string; detail: string }[];
    }[];
  } | null;
  history: { created_at: string; overall_score: number; risk_level: RiskLevel }[];
  privacy_note: string;
}

// ---- admin & ML ----
export interface Setting {
  key: string;
  value: number;
  default: number;
  minimum: number;
  maximum: number;
  group: string;
  label: string;
  description: string;
  is_integer: boolean;
}

export interface ModelVersionRow {
  id: number;
  version: string;
  regression_algorithm: string;
  classification_algorithm: string;
  dataset_version: string;
  is_synthetic_data: boolean;
  trained_at: string;
  metrics: Record<string, Record<string, number>>;
  is_active: boolean;
}

export interface CvRow {
  name: string;
  baseline: boolean;
  seconds: number;
  [metric: string]: number | string | boolean;
}

export interface ModelCard {
  version: string;
  trained_at: string;
  dataset: {
    version: string;
    sha256: string;
    synthetic: boolean;
    rows_raw: number;
    rows_clean: number;
    students: number;
    split: { train: number; validation: number; test: number };
    split_strategy: string;
    target_mean: number;
    fail_rate: number;
  };
  pass_mark: number;
  features: { name: string; label: string; unit: string; description: string; actionable: boolean; required: boolean }[];
  regression: {
    selected: string;
    tuned_params: Record<string, number> | null;
    cv_results: CvRow[];
    test: Record<string, number>;
    test_baseline_mean: Record<string, number>;
    test_by_category: Record<string, Record<string, number>>;
  };
  classification: {
    selected: string;
    tuned_params: Record<string, number> | null;
    cv_results: CvRow[];
    calibration_method: string;
    test: Record<string, number> & {
      confusion_matrix: { labels: string[]; predicted_fail: number[]; predicted_pass: number[] };
    };
    calibration_bins: { bin: string; mean_predicted: number; observed_pass_rate: number; count: number }[];
    regression_classifier_agreement: number;
  };
  interval: { method: string; target_coverage: number; halfwidth: number; test_coverage: number };
  explainability: {
    method: string;
    background_rows: number;
    global_importance: { feature: string; mean_abs_contribution: number; direction?: number }[];
    partial_dependence: Record<string, { value: number; predicted: number }[]>;
    additivity_max_error: number;
  };
  data_quality: { cleaning: Record<string, unknown> };
  limitations: string[];
}

export interface FacultyAssignment {
  id: number;
  faculty_id: number;
  faculty_name: string;
  faculty_email: string;
  class_section_id: number;
  class_code: string;
  subject_id: number | null;
  subject_code: string | null;
  subject_name: string | null;
  role: "mentor" | "subject_teacher";
  source?: DataSource;
}

export interface CurriculumEntry {
  id: number;
  subject_id: number;
  code: string;
  name: string;
  exam_date: string | null;
  planned_lectures: number | null;
  is_elective: boolean;
}

export interface AdminClass {
  id: number;
  code: string;
  name: string;
  program: string;
  semester: number;
  academic_year: string;
  institution: string | null;
  student_count: number;
  curriculum: CurriculumEntry[];
  faculty: FacultyAssignment[];
}

export interface AdminFaculty {
  id: number;
  name: string;
  email: string;
  department: string;
  designation: string;
  employee_code: string | null;
  assignments: FacultyAssignment[];
  college_linked?: boolean;
}

// --- College ERP integration -----------------------------------------------------------------
export interface CollegeStatus {
  enabled: boolean;
  institution: string | null;
  linked: boolean;
  identifier: string | null;
  linked_at: string | null;
  synced_at: string | null;
}

export interface CollegeChallenge {
  challenge_id: string;
  sent_to: string;
  expires_in_seconds: number;
}

export interface CollegeImport {
  subjects?: number;
  assessments?: number;
  attendance_snapshots?: number;
  assignment_snapshots?: number;
  assignments?: number;
  submitted?: number;
  semesters?: number;
  topics_rated?: number;
  recalculated?: boolean;
  changes?: string[];
}

export interface SyncRunRow {
  id: number;
  kind: string;
  trigger: string;
  status: "ok" | "error";
  events: number;
  students: number;
  recalculated: number;
  message: string;
  started_at: string;
  finished_at: string | null;
}

export interface IntegrationView {
  enabled: boolean;
  api_url: string | null;
  webhooks: boolean;
  poll_seconds: number;
  cursor: number;
  last_check: string | null;
  running: boolean;
  students: { total: number; linked: number };
  faculty_linked: number;
  runs: SyncRunRow[];
}
