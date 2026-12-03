import { api, download } from "./api";
import type {
  AdminClass,
  AdminFaculty,
  Alert,
  Assessment,
  AssignmentRecord,
  CurriculumEntry,
  FacultyAssignment,
  AttendanceRecord,
  AttentionItem,
  ClassOverview,
  ClassSection,
  CollegeChallenge,
  CollegeImport,
  CollegeStatus,
  CurriculumSubject,
  Dashboard,
  DemoPrediction,
  DistributionPoint,
  FacultyClass,
  HistoryPoint,
  IntegrationView,
  ModelCard,
  ModelVersionRow,
  Mutation,
  Page,
  PlanProgress,
  PlanTask,
  Prediction,
  PreviousPerformance,
  Profile,
  Progress,
  Recalculation,
  Recommendation,
  Report,
  ReportSummary,
  Setting,
  StudentDetail,
  StudyLog,
  StudyPlan,
  SubjectAnalytics,
  SubjectData,
  TokenResponse,
  TrendPoint,
  User,
  WhatIfResult,
} from "./types";

export const authApi = {
  login: (email: string, password: string) =>
    api<TokenResponse>("/auth/login", { method: "POST", body: { email, password }, auth: false }),
  register: (body: {
    email: string;
    password: string;
    full_name: string;
    role: "student" | "faculty";
    invite_code?: string;
    referral_code?: string;
  }) => api<TokenResponse>("/auth/register", { method: "POST", body, auth: false }),
  logout: () => api<{ message: string }>("/auth/logout", { method: "POST", auth: false }),
  /** Student sign-up through the college ERP: name + PRN -> code to the college email -> account with imported data. */
  collegeSignupStart: (prn: string, full_name: string) =>
    api<CollegeChallenge>("/auth/register/college/start", { method: "POST", body: { prn, full_name }, auth: false }),
  collegeSignupVerify: (body: { challenge_id: string; code: string; password: string; referral_code?: string }) =>
    api<TokenResponse>("/auth/register/college/verify", { method: "POST", body, auth: false }),
  me: () => api<User>("/auth/me"),
};

export const collegeApi = {
  status: () => api<CollegeStatus>("/college/status"),
  start: (identifier: string, full_name: string) =>
    api<CollegeChallenge>("/college/link/start", { method: "POST", body: { identifier, full_name } }),
  verify: (challenge_id: string, code: string) =>
    api<{ status: CollegeStatus; imported: CollegeImport }>("/college/link/verify", {
      method: "POST",
      body: { challenge_id, code },
    }),
  sync: () => api<{ status: CollegeStatus; imported: CollegeImport }>("/college/sync", { method: "POST" }),
};

export const metaApi = {
  college: () => api<{ enabled: boolean; institution: string | null }>("/meta/college", { auth: false }),
  classes: () => api<ClassSection[]>("/meta/classes", { auth: false }),
  curriculum: (classId: number) => api<CurriculumSubject[]>(`/meta/classes/${classId}/curriculum`, { auth: false }),
};

export const studentApi = {
  profile: () => api<Profile>("/students/me/profile"),
  updateProfile: (body: Partial<Omit<Profile, "previous_performance" | "class_section">>) =>
    api<Profile>("/students/me/profile", { method: "PATCH", body }),
  joinClass: (class_section_id: number, roll_number: string) =>
    api<Profile>("/students/me/class", { method: "POST", body: { class_section_id, roll_number } }),
  completeOnboarding: () => api<{ prediction_id: number }>("/students/me/onboarding/complete", { method: "POST" }),
  dashboard: () => api<Dashboard>("/students/me/dashboard"),
  progress: () => api<Progress>("/students/me/progress"),
  savePreviousPerformance: (body: { semester: number; sgpa?: number | null; percentage?: number | null; backlogs?: number }) =>
    api<Mutation<PreviousPerformance>>("/students/me/previous-performance", { method: "PUT", body }),
  deletePreviousPerformance: (id: number) =>
    api<{ message: string }>(`/students/me/previous-performance/${id}`, { method: "DELETE" }),
  recordResult: (subjectId: number, score: number) =>
    api<{ message: string }>(`/students/me/results/${subjectId}`, { method: "PUT", body: { score } }),
};

const AD = "/academic-data";
export const academicApi = {
  subjects: () => api<SubjectData[]>(`${AD}/subjects`),
  available: () => api<CurriculumSubject[]>(`${AD}/available-subjects`),
  setEnrolment: (subjectId: number, active: boolean) =>
    api<Recalculation>(`${AD}/subjects/${subjectId}/enrolment`, { method: "PUT", body: { active } }),
  updateDetails: (subjectId: number, body: { self_reported_weekly_hours?: number | null; prerequisite_pct?: number | null }) =>
    api<Recalculation>(`${AD}/subjects/${subjectId}`, { method: "PATCH", body }),
  assessments: (subjectId: number) => api<Assessment[]>(`${AD}/subjects/${subjectId}/assessments`),
  addAssessment: (subjectId: number, body: Omit<Assessment, "id">) =>
    api<Mutation<Assessment>>(`${AD}/subjects/${subjectId}/assessments`, { method: "POST", body }),
  updateAssessment: (id: number, body: Partial<Omit<Assessment, "id">>) =>
    api<Mutation<Assessment>>(`${AD}/assessments/${id}`, { method: "PATCH", body }),
  deleteAssessment: (id: number) => api<Recalculation>(`${AD}/assessments/${id}`, { method: "DELETE" }),
  attendance: (subjectId: number) => api<AttendanceRecord[]>(`${AD}/subjects/${subjectId}/attendance`),
  saveAttendance: (subjectId: number, lectures_attended: number, lectures_held: number) =>
    api<Mutation<AttendanceRecord>>(`${AD}/subjects/${subjectId}/attendance`, {
      method: "POST",
      body: { lectures_attended, lectures_held },
    }),
  deleteAttendance: (id: number) => api<Recalculation>(`${AD}/attendance/${id}`, { method: "DELETE" }),
  assignments: (subjectId: number) => api<AssignmentRecord[]>(`${AD}/subjects/${subjectId}/assignments`),
  saveAssignments: (subjectId: number, completed_assignments: number, total_assignments: number) =>
    api<Mutation<AssignmentRecord>>(`${AD}/subjects/${subjectId}/assignments`, {
      method: "POST",
      body: { completed_assignments, total_assignments },
    }),
  deleteAssignments: (id: number) => api<Recalculation>(`${AD}/assignments/${id}`, { method: "DELETE" }),
  studyLogs: (subjectId: number) => api<StudyLog[]>(`${AD}/subjects/${subjectId}/study-logs`),
  logStudy: (subjectId: number, body: { minutes: number; studied_on?: string; topic_id?: number | null; note?: string }) =>
    api<Mutation<StudyLog>>(`${AD}/subjects/${subjectId}/study-logs`, { method: "POST", body }),
  deleteStudyLog: (id: number) => api<Recalculation>(`${AD}/study-logs/${id}`, { method: "DELETE" }),
  rateTopic: (topicId: number, confidence: number) =>
    api<{ topic_id: number; confidence: number }>(`${AD}/topics/${topicId}/rating`, { method: "PUT", body: { confidence } }),
};

export const predictionApi = {
  latest: () => api<Prediction>("/predictions/latest"),
  recalculate: () => api<Prediction>("/predictions", { method: "POST" }),
  history: (limit = 30) => api<HistoryPoint[]>("/predictions/history", { query: { limit } }),
  get: (id: number) => api<Prediction>(`/predictions/${id}`),
  whatIf: (body: {
    subject_id: number;
    study_hours_per_week?: number;
    attendance_pct?: number;
    assignment_completion_pct?: number;
    internal_pct?: number;
  }) => api<WhatIfResult>("/predictions/what-if", { method: "POST", body }),
};

export const recommendationApi = {
  list: (status: "active" | "completed" | "dismissed" | "all" = "active") =>
    api<Recommendation[]>("/recommendations", { query: { status } }),
  update: (id: number, body: { status?: "active" | "completed" | "dismissed"; helpful?: boolean }) =>
    api<Recommendation>(`/recommendations/${id}`, { method: "PATCH", body }),
};

export const planApi = {
  current: () => api<StudyPlan>("/study-plans/current"),
  generate: () => api<StudyPlan>("/study-plans/generate", { method: "POST" }),
  updateTask: (
    id: number,
    body: { status?: "pending" | "completed" | "skipped"; scheduled_date?: string; duration_minutes?: number; title?: string; confidence?: number },
  ) =>
    api<{ task: PlanTask; progress: PlanProgress; recalculation: Recalculation | null }>(`/study-plans/tasks/${id}`, {
      method: "PATCH",
      body,
    }),
  addTask: (body: { subject_id: number; title: string; scheduled_date: string; duration_minutes: number }) =>
    api<PlanTask>("/study-plans/current/tasks", { method: "POST", body }),
  deleteTask: (id: number) => api<{ message: string }>(`/study-plans/tasks/${id}`, { method: "DELETE" }),
};

export const alertApi = {
  list: (unreadOnly = false) => api<Alert[]>("/alerts", { query: { unread_only: unreadOnly } }),
  count: () => api<{ unread: number; critical_unread: number }>("/alerts/count"),
  markRead: (id: number, read = true) => api<Alert>(`/alerts/${id}/read`, { method: "PATCH", query: { read } }),
  readAll: () => api<{ message: string }>("/alerts/read-all", { method: "POST" }),
};

export const reportApi = {
  list: () => api<ReportSummary[]>("/reports/weekly"),
  generate: () => api<Report>("/reports/weekly/generate", { method: "POST" }),
  get: (id: number) => api<Report>(`/reports/weekly/${id}`),
  pdf: (id: number, weekStart: string) => download(`/reports/weekly/${id}/pdf`, `kairos-report-${weekStart}.pdf`),
  classPdf: (classId: number, code: string) => download(`/reports/class/${classId}/pdf`, `kairos-class-${code}.pdf`),
};

const FA = "/analytics/faculty";
export interface FacultyFilters {
  subject_id?: number | null;
  risk?: string | null;
}
export const facultyApi = {
  classes: () => api<FacultyClass[]>(`${FA}/classes`),
  overview: (classId: number, filters: FacultyFilters) =>
    api<ClassOverview>(`${FA}/classes/${classId}/overview`, { query: { ...filters } }),
  subjects: (classId: number, risk?: string | null) =>
    api<SubjectAnalytics[]>(`${FA}/classes/${classId}/subjects`, { query: { risk } }),
  trends: (classId: number, weeks: number, subjectId?: number | null) =>
    api<TrendPoint[]>(`${FA}/classes/${classId}/trends`, { query: { weeks, subject_id: subjectId } }),
  attention: (classId: number, filters: FacultyFilters & { page?: number; page_size?: number; q?: string }) =>
    api<Page<AttentionItem>>(`${FA}/classes/${classId}/attention`, { query: { ...filters } }),
  distribution: (classId: number, subjectId?: number | null) =>
    api<DistributionPoint[]>(`${FA}/classes/${classId}/distribution`, { query: { subject_id: subjectId } }),
  student: (studentId: number) => api<StudentDetail>(`${FA}/students/${studentId}`),
};

export const mlApi = {
  demoPredict: (body: Record<string, number | string | boolean | null>, signal?: AbortSignal) =>
    api<DemoPrediction>("/ml/demo-predict", { method: "POST", body, auth: false, signal }),
  modelCard: () => api<ModelCard>("/ml/model-card", { auth: false }),
};

export const adminApi = {
  settings: () => api<Setting[]>("/admin/settings"),
  updateSettings: (values: Record<string, number>) =>
    api<Setting[]>("/admin/settings", { method: "PUT", body: { values } }),
  models: () => api<ModelVersionRow[]>("/admin/models"),
  activate: (id: number) => api<{ active: string }>(`/admin/models/${id}/activate`, { method: "POST" }),
  overview: () => api<{ users_by_role: Record<string, number>; students_onboarded: number; predictions: number; model_loaded: boolean }>("/admin/overview"),
  classes: () => api<AdminClass[]>("/admin/classes"),
  updateClassSubject: (id: number, body: { exam_date?: string | null; planned_lectures?: number | null; is_elective?: boolean }) =>
    api<CurriculumEntry>(`/admin/class-subjects/${id}`, { method: "PATCH", body }),
  faculty: () => api<AdminFaculty[]>("/admin/faculty"),
  assign: (body: { faculty_id: number; class_section_id: number; subject_id?: number | null }) =>
    api<FacultyAssignment>("/admin/faculty-assignments", { method: "POST", body }),
  unassign: (id: number) => api<{ message: string }>(`/admin/faculty-assignments/${id}`, { method: "DELETE" }),
  integration: () => api<IntegrationView>("/admin/integration"),
  integrationSync: (mode: "changes" | "full") =>
    api<{ result: { events: number; students: number; recalculated: number; error: string | null; skipped: boolean }; integration: IntegrationView }>(
      "/admin/integration/sync",
      { method: "POST", body: { mode } },
    ),
};
