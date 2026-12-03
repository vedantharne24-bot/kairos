-- Kairos schema for MySQL 8 (generated from the SQLAlchemy models; Alembic is the source of truth).
-- Character set: utf8mb4. Engine: InnoDB.

CREATE TABLE institutions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	code VARCHAR(20) NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	city VARCHAR(100) NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_institutions PRIMARY KEY (id), 
	CONSTRAINT uq_institutions_code UNIQUE (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;


CREATE TABLE integration_state (
	`key` VARCHAR(60) NOT NULL, 
	value TEXT, 
	lease_until DATETIME, 
	updated_at DATETIME NOT NULL, 
	CONSTRAINT pk_integration_state PRIMARY KEY (`key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;


CREATE TABLE model_versions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	version VARCHAR(60) NOT NULL, 
	regression_algorithm VARCHAR(60) NOT NULL, 
	classification_algorithm VARCHAR(60) NOT NULL, 
	dataset_version VARCHAR(60) NOT NULL, 
	is_synthetic_data BOOL NOT NULL, 
	trained_at DATETIME NOT NULL, 
	metrics JSON NOT NULL, 
	artifact_path VARCHAR(500) NOT NULL, 
	is_active BOOL NOT NULL, 
	registered_at DATETIME NOT NULL, 
	CONSTRAINT pk_model_versions PRIMARY KEY (id), 
	CONSTRAINT uq_model_versions_version UNIQUE (version)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;


CREATE TABLE roles (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	name VARCHAR(11) NOT NULL, 
	description VARCHAR(200) NOT NULL, 
	CONSTRAINT pk_roles PRIMARY KEY (id), 
	CONSTRAINT uq_roles_name UNIQUE (name), 
	CONSTRAINT ck_roles_role_name CHECK (name IN ('student', 'faculty', 'admin'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;


CREATE TABLE subjects (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	code VARCHAR(20) NOT NULL, 
	name VARCHAR(150) NOT NULL, 
	category VARCHAR(16) NOT NULL, 
	credits INTEGER NOT NULL, 
	has_lab BOOL NOT NULL, 
	internal_max FLOAT NOT NULL, 
	lab_max FLOAT, 
	lectures_per_week INTEGER NOT NULL, 
	description TEXT NOT NULL, 
	prerequisite_code VARCHAR(20), 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_subjects PRIMARY KEY (id), 
	CONSTRAINT ck_subjects_credits_range CHECK (credits BETWEEN 1 AND 10), 
	CONSTRAINT ck_subjects_internal_max_positive CHECK (internal_max > 0), 
	CONSTRAINT uq_subjects_code UNIQUE (code), 
	CONSTRAINT ck_subjects_subject_category CHECK (category IN ('theory', 'programming', 'mathematical'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;


CREATE TABLE sync_runs (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	kind VARCHAR(20) NOT NULL, 
	`trigger` VARCHAR(20) NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	events INTEGER NOT NULL, 
	students INTEGER NOT NULL, 
	recalculated INTEGER NOT NULL, 
	message VARCHAR(500) NOT NULL, 
	started_at DATETIME NOT NULL, 
	finished_at DATETIME, 
	CONSTRAINT pk_sync_runs PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;


CREATE TABLE class_sections (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	institution_id INTEGER NOT NULL, 
	code VARCHAR(30) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	program VARCHAR(120) NOT NULL, 
	year_of_study INTEGER NOT NULL, 
	semester INTEGER NOT NULL, 
	academic_year VARCHAR(9) NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_class_sections PRIMARY KEY (id), 
	CONSTRAINT uq_class_sections_institution_id_code_academic_year UNIQUE (institution_id, code, academic_year), 
	CONSTRAINT fk_class_sections_institution_id_institutions FOREIGN KEY(institution_id) REFERENCES institutions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_class_sections_institution_id ON class_sections (institution_id);

CREATE TABLE topics (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	subject_id INTEGER NOT NULL, 
	unit_no INTEGER NOT NULL, 
	name VARCHAR(150) NOT NULL, 
	weightage_pct FLOAT NOT NULL, 
	position INTEGER NOT NULL, 
	CONSTRAINT pk_topics PRIMARY KEY (id), 
	CONSTRAINT uq_topics_subject_id_name UNIQUE (subject_id, name), 
	CONSTRAINT fk_topics_subject_id_subjects FOREIGN KEY(subject_id) REFERENCES subjects (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_topics_subject_id ON topics (subject_id);

CREATE TABLE users (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	email VARCHAR(255) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	full_name VARCHAR(120) NOT NULL, 
	role_id INTEGER NOT NULL, 
	is_active BOOL NOT NULL, 
	referral_code VARCHAR(16) NOT NULL, 
	referred_by_id INTEGER, 
	last_login_at DATETIME, 
	updated_at DATETIME NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_users PRIMARY KEY (id), 
	CONSTRAINT fk_users_role_id_roles FOREIGN KEY(role_id) REFERENCES roles (id) ON DELETE RESTRICT, 
	CONSTRAINT uq_users_referral_code UNIQUE (referral_code), 
	CONSTRAINT fk_users_referred_by_id_users FOREIGN KEY(referred_by_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE UNIQUE INDEX ix_users_email ON users (email);
CREATE INDEX ix_users_role_id ON users (role_id);

CREATE TABLE app_settings (
	`key` VARCHAR(60) NOT NULL, 
	value JSON NOT NULL, 
	updated_at DATETIME NOT NULL, 
	updated_by_id INTEGER, 
	CONSTRAINT pk_app_settings PRIMARY KEY (`key`), 
	CONSTRAINT fk_app_settings_updated_by_id_users FOREIGN KEY(updated_by_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;


CREATE TABLE class_subjects (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	class_section_id INTEGER NOT NULL, 
	subject_id INTEGER NOT NULL, 
	exam_date DATE, 
	planned_lectures INTEGER, 
	is_elective BOOL NOT NULL, 
	CONSTRAINT pk_class_subjects PRIMARY KEY (id), 
	CONSTRAINT uq_class_subjects_class_section_id_subject_id UNIQUE (class_section_id, subject_id), 
	CONSTRAINT fk_class_subjects_class_section_id_class_sections FOREIGN KEY(class_section_id) REFERENCES class_sections (id) ON DELETE CASCADE, 
	CONSTRAINT fk_class_subjects_subject_id_subjects FOREIGN KEY(subject_id) REFERENCES subjects (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_class_subjects_class_section_id ON class_subjects (class_section_id);
CREATE INDEX ix_class_subjects_subject_id ON class_subjects (subject_id);

CREATE TABLE faculty_profiles (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	employee_code VARCHAR(30), 
	department VARCHAR(120) NOT NULL, 
	designation VARCHAR(80) NOT NULL, 
	college_linked_at DATETIME, 
	updated_at DATETIME NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_faculty_profiles PRIMARY KEY (id), 
	CONSTRAINT uq_faculty_profiles_user_id UNIQUE (user_id), 
	CONSTRAINT fk_faculty_profiles_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	CONSTRAINT uq_faculty_profiles_employee_code UNIQUE (employee_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;


CREATE TABLE refresh_tokens (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	token_hash VARCHAR(64) NOT NULL, 
	family_id VARCHAR(36) NOT NULL, 
	expires_at DATETIME NOT NULL, 
	revoked_at DATETIME, 
	user_agent VARCHAR(255) NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_refresh_tokens PRIMARY KEY (id), 
	CONSTRAINT fk_refresh_tokens_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	CONSTRAINT uq_refresh_tokens_token_hash UNIQUE (token_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_refresh_tokens_family_id ON refresh_tokens (family_id);
CREATE INDEX ix_refresh_tokens_user_id ON refresh_tokens (user_id);

CREATE TABLE student_profiles (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	class_section_id INTEGER, 
	roll_number VARCHAR(20), 
	program VARCHAR(120) NOT NULL, 
	year_of_study INTEGER, 
	semester INTEGER, 
	target_score INTEGER NOT NULL, 
	weekly_study_hours_available FLOAT NOT NULL, 
	study_days VARCHAR(40) NOT NULL, 
	session_minutes INTEGER NOT NULL, 
	share_with_faculty BOOL NOT NULL, 
	notify_email BOOL NOT NULL, 
	notify_whatsapp BOOL NOT NULL, 
	phone VARCHAR(20), 
	onboarding_step INTEGER NOT NULL, 
	onboarding_completed_at DATETIME, 
	last_daily_check_on DATE, 
	prn VARCHAR(20), 
	college_linked_at DATETIME, 
	college_synced_at DATETIME, 
	updated_at DATETIME NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_student_profiles PRIMARY KEY (id), 
	CONSTRAINT uq_student_profiles_class_section_id_roll_number UNIQUE (class_section_id, roll_number), 
	CONSTRAINT ck_student_profiles_target_score_range CHECK (target_score BETWEEN 40 AND 100), 
	CONSTRAINT ck_student_profiles_available_hours_range CHECK (weekly_study_hours_available BETWEEN 1 AND 80), 
	CONSTRAINT ck_student_profiles_session_minutes_range CHECK (session_minutes BETWEEN 20 AND 180), 
	CONSTRAINT uq_student_profiles_user_id UNIQUE (user_id), 
	CONSTRAINT fk_student_profiles_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	CONSTRAINT fk_student_profiles_class_section_id_class_sections FOREIGN KEY(class_section_id) REFERENCES class_sections (id) ON DELETE SET NULL, 
	CONSTRAINT uq_student_profiles_prn UNIQUE (prn)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_student_profiles_class_section_id ON student_profiles (class_section_id);

CREATE TABLE access_logs (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	actor_user_id INTEGER NOT NULL, 
	student_id INTEGER NOT NULL, 
	action VARCHAR(60) NOT NULL, 
	ip_address VARCHAR(45) NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_access_logs PRIMARY KEY (id), 
	CONSTRAINT fk_access_logs_actor_user_id_users FOREIGN KEY(actor_user_id) REFERENCES users (id) ON DELETE CASCADE, 
	CONSTRAINT fk_access_logs_student_id_student_profiles FOREIGN KEY(student_id) REFERENCES student_profiles (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_access_logs_actor_user_id ON access_logs (actor_user_id);
CREATE INDEX ix_access_logs_student_created ON access_logs (student_id, created_at);

CREATE TABLE achievements (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_id INTEGER NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	title VARCHAR(80) NOT NULL, 
	description VARCHAR(255) NOT NULL, 
	awarded_at DATETIME NOT NULL, 
	CONSTRAINT pk_achievements PRIMARY KEY (id), 
	CONSTRAINT uq_achievements_student_id_code UNIQUE (student_id, code), 
	CONSTRAINT fk_achievements_student_id_student_profiles FOREIGN KEY(student_id) REFERENCES student_profiles (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_achievements_student_id ON achievements (student_id);

CREATE TABLE faculty_classes (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	faculty_id INTEGER NOT NULL, 
	class_section_id INTEGER NOT NULL, 
	subject_id INTEGER, 
	`role` VARCHAR(19) NOT NULL, 
	source VARCHAR(10) NOT NULL DEFAULT 'manual', 
	CONSTRAINT pk_faculty_classes PRIMARY KEY (id), 
	CONSTRAINT uq_faculty_classes_faculty_id_class_section_id_subject_id UNIQUE (faculty_id, class_section_id, subject_id), 
	CONSTRAINT fk_faculty_classes_faculty_id_faculty_profiles FOREIGN KEY(faculty_id) REFERENCES faculty_profiles (id) ON DELETE CASCADE, 
	CONSTRAINT fk_faculty_classes_class_section_id_class_sections FOREIGN KEY(class_section_id) REFERENCES class_sections (id) ON DELETE CASCADE, 
	CONSTRAINT fk_faculty_classes_subject_id_subjects FOREIGN KEY(subject_id) REFERENCES subjects (id) ON DELETE CASCADE, 
	CONSTRAINT ck_faculty_classes_faculty_role CHECK (`role` IN ('mentor', 'subject_teacher'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_faculty_classes_class_section_id ON faculty_classes (class_section_id);
CREATE INDEX ix_faculty_classes_faculty_id ON faculty_classes (faculty_id);

CREATE TABLE predictions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_id INTEGER NOT NULL, 
	model_version_id INTEGER NOT NULL, 
	overall_score FLOAT NOT NULL, 
	interval_low FLOAT NOT NULL, 
	interval_high FLOAT NOT NULL, 
	pass_probability FLOAT NOT NULL, 
	risk_level VARCHAR(10) NOT NULL, 
	reliability VARCHAR(12) NOT NULL, 
	data_completeness FLOAT NOT NULL, 
	`trigger` VARCHAR(15) NOT NULL, 
	is_superseded BOOL NOT NULL, 
	input_hash VARCHAR(64) NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_predictions PRIMARY KEY (id), 
	CONSTRAINT fk_predictions_student_id_student_profiles FOREIGN KEY(student_id) REFERENCES student_profiles (id) ON DELETE CASCADE, 
	CONSTRAINT fk_predictions_model_version_id_model_versions FOREIGN KEY(model_version_id) REFERENCES model_versions (id) ON DELETE RESTRICT, 
	CONSTRAINT ck_predictions_risk_level CHECK (risk_level IN ('low', 'medium', 'high')), 
	CONSTRAINT ck_predictions_reliability CHECK (reliability IN ('high', 'moderate', 'low')), 
	CONSTRAINT ck_predictions_prediction_trigger CHECK (`trigger` IN ('onboarding', 'manual', 'data_change', 'scheduled', 'seed'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_predictions_is_superseded ON predictions (is_superseded);
CREATE INDEX ix_predictions_student_created ON predictions (student_id, created_at);

CREATE TABLE previous_performance (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_id INTEGER NOT NULL, 
	semester INTEGER NOT NULL, 
	sgpa FLOAT, 
	percentage FLOAT, 
	backlogs INTEGER NOT NULL, 
	source VARCHAR(10) NOT NULL DEFAULT 'manual', 
	updated_at DATETIME NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_previous_performance PRIMARY KEY (id), 
	CONSTRAINT uq_previous_performance_student_id_semester UNIQUE (student_id, semester), 
	CONSTRAINT ck_previous_performance_sgpa_range CHECK (sgpa IS NULL OR sgpa BETWEEN 0 AND 10), 
	CONSTRAINT ck_previous_performance_percentage_range CHECK (percentage IS NULL OR percentage BETWEEN 0 AND 100), 
	CONSTRAINT ck_previous_performance_backlogs_non_negative CHECK (backlogs >= 0), 
	CONSTRAINT fk_previous_performance_student_id_student_profiles FOREIGN KEY(student_id) REFERENCES student_profiles (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_previous_performance_student_id ON previous_performance (student_id);

CREATE TABLE student_subjects (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_id INTEGER NOT NULL, 
	subject_id INTEGER NOT NULL, 
	class_subject_id INTEGER, 
	self_reported_weekly_hours FLOAT, 
	prerequisite_pct FLOAT, 
	is_active BOOL NOT NULL, 
	source VARCHAR(10) NOT NULL DEFAULT 'manual', 
	updated_at DATETIME NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_student_subjects PRIMARY KEY (id), 
	CONSTRAINT uq_student_subjects_student_id_subject_id UNIQUE (student_id, subject_id), 
	CONSTRAINT ck_student_subjects_self_reported_hours_range CHECK (self_reported_weekly_hours IS NULL OR self_reported_weekly_hours BETWEEN 0 AND 60), 
	CONSTRAINT ck_student_subjects_prerequisite_range CHECK (prerequisite_pct IS NULL OR prerequisite_pct BETWEEN 0 AND 100), 
	CONSTRAINT fk_student_subjects_student_id_student_profiles FOREIGN KEY(student_id) REFERENCES student_profiles (id) ON DELETE CASCADE, 
	CONSTRAINT fk_student_subjects_subject_id_subjects FOREIGN KEY(subject_id) REFERENCES subjects (id) ON DELETE CASCADE, 
	CONSTRAINT fk_student_subjects_class_subject_id_class_subjects FOREIGN KEY(class_subject_id) REFERENCES class_subjects (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_student_subjects_student_id ON student_subjects (student_id);
CREATE INDEX ix_student_subjects_subject_id ON student_subjects (subject_id);

CREATE TABLE topic_ratings (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_id INTEGER NOT NULL, 
	topic_id INTEGER NOT NULL, 
	confidence INTEGER NOT NULL, 
	source VARCHAR(10) NOT NULL DEFAULT 'self', 
	updated_at DATETIME NOT NULL, 
	CONSTRAINT pk_topic_ratings PRIMARY KEY (id), 
	CONSTRAINT uq_topic_ratings_student_id_topic_id UNIQUE (student_id, topic_id), 
	CONSTRAINT ck_topic_ratings_confidence_range CHECK (confidence BETWEEN 1 AND 5), 
	CONSTRAINT fk_topic_ratings_student_id_student_profiles FOREIGN KEY(student_id) REFERENCES student_profiles (id) ON DELETE CASCADE, 
	CONSTRAINT fk_topic_ratings_topic_id_topics FOREIGN KEY(topic_id) REFERENCES topics (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_topic_ratings_student_id ON topic_ratings (student_id);

CREATE TABLE academic_records (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_subject_id INTEGER NOT NULL, 
	component VARCHAR(13) NOT NULL, 
	title VARCHAR(80) NOT NULL, 
	marks_obtained FLOAT NOT NULL, 
	max_marks FLOAT NOT NULL, 
	assessed_on DATE NOT NULL, 
	source VARCHAR(10) NOT NULL DEFAULT 'manual', 
	external_ref VARCHAR(40), 
	updated_at DATETIME NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_academic_records PRIMARY KEY (id), 
	CONSTRAINT ck_academic_records_max_marks_range CHECK (max_marks > 0 AND max_marks <= 200), 
	CONSTRAINT ck_academic_records_marks_within_max CHECK (marks_obtained >= 0 AND marks_obtained <= max_marks), 
	CONSTRAINT fk_academic_records_student_subject_id_student_subjects FOREIGN KEY(student_subject_id) REFERENCES student_subjects (id) ON DELETE CASCADE, 
	CONSTRAINT ck_academic_records_assessment_component CHECK (component IN ('unit_test', 'mid_sem', 'quiz', 'lab', 'other'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_academic_records_ss_date ON academic_records (student_subject_id, assessed_on);

CREATE TABLE alerts (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_id INTEGER NOT NULL, 
	alert_type VARCHAR(40) NOT NULL, 
	severity VARCHAR(12) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	message TEXT NOT NULL, 
	subject_id INTEGER, 
	prediction_id INTEGER, 
	dedupe_key VARCHAR(120) NOT NULL, 
	is_read BOOL NOT NULL, 
	read_at DATETIME, 
	details JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_alerts PRIMARY KEY (id), 
	CONSTRAINT fk_alerts_student_id_student_profiles FOREIGN KEY(student_id) REFERENCES student_profiles (id) ON DELETE CASCADE, 
	CONSTRAINT ck_alerts_alert_severity CHECK (severity IN ('info', 'warning', 'critical')), 
	CONSTRAINT fk_alerts_subject_id_subjects FOREIGN KEY(subject_id) REFERENCES subjects (id) ON DELETE CASCADE, 
	CONSTRAINT fk_alerts_prediction_id_predictions FOREIGN KEY(prediction_id) REFERENCES predictions (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_alerts_student_dedupe ON alerts (student_id, dedupe_key, created_at);
CREATE INDEX ix_alerts_student_read ON alerts (student_id, is_read);

CREATE TABLE assignment_records (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_subject_id INTEGER NOT NULL, 
	completed_assignments INTEGER NOT NULL, 
	total_assignments INTEGER NOT NULL, 
	recorded_on DATE NOT NULL, 
	source VARCHAR(10) NOT NULL DEFAULT 'manual', 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_assignment_records PRIMARY KEY (id), 
	CONSTRAINT ck_assignment_records_total_non_negative CHECK (total_assignments >= 0), 
	CONSTRAINT ck_assignment_records_completed_within_total CHECK (completed_assignments >= 0 AND completed_assignments <= total_assignments), 
	CONSTRAINT fk_assignment_records_student_subject_id_student_subjects FOREIGN KEY(student_subject_id) REFERENCES student_subjects (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_assignment_records_ss_date ON assignment_records (student_subject_id, recorded_on);

CREATE TABLE attendance_records (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_subject_id INTEGER NOT NULL, 
	lectures_attended INTEGER NOT NULL, 
	lectures_held INTEGER NOT NULL, 
	recorded_on DATE NOT NULL, 
	source VARCHAR(10) NOT NULL DEFAULT 'manual', 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_attendance_records PRIMARY KEY (id), 
	CONSTRAINT ck_attendance_records_held_positive CHECK (lectures_held > 0), 
	CONSTRAINT ck_attendance_records_attended_within_held CHECK (lectures_attended >= 0 AND lectures_attended <= lectures_held), 
	CONSTRAINT fk_attendance_records_student_subject_id_student_subjects FOREIGN KEY(student_subject_id) REFERENCES student_subjects (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_attendance_records_ss_date ON attendance_records (student_subject_id, recorded_on);

CREATE TABLE exam_results (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_subject_id INTEGER NOT NULL, 
	score FLOAT NOT NULL, 
	notes VARCHAR(200) NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_exam_results PRIMARY KEY (id), 
	CONSTRAINT ck_exam_results_score_range CHECK (score BETWEEN 0 AND 100), 
	CONSTRAINT uq_exam_results_student_subject_id UNIQUE (student_subject_id), 
	CONSTRAINT fk_exam_results_student_subject_id_student_subjects FOREIGN KEY(student_subject_id) REFERENCES student_subjects (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;


CREATE TABLE recommendations (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_id INTEGER NOT NULL, 
	prediction_id INTEGER, 
	subject_id INTEGER, 
	rec_type VARCHAR(40) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	rationale TEXT NOT NULL, 
	steps JSON NOT NULL, 
	estimated_impact FLOAT, 
	priority INTEGER NOT NULL, 
	effort_minutes_per_week INTEGER, 
	status VARCHAR(13) NOT NULL, 
	helpful BOOL, 
	updated_at DATETIME NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_recommendations PRIMARY KEY (id), 
	CONSTRAINT fk_recommendations_student_id_student_profiles FOREIGN KEY(student_id) REFERENCES student_profiles (id) ON DELETE CASCADE, 
	CONSTRAINT fk_recommendations_prediction_id_predictions FOREIGN KEY(prediction_id) REFERENCES predictions (id) ON DELETE SET NULL, 
	CONSTRAINT fk_recommendations_subject_id_subjects FOREIGN KEY(subject_id) REFERENCES subjects (id) ON DELETE CASCADE, 
	CONSTRAINT ck_recommendations_recommendation_status CHECK (status IN ('active', 'completed', 'dismissed', 'expired'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_recommendations_student_status ON recommendations (student_id, status);

CREATE TABLE study_plans (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_id INTEGER NOT NULL, 
	prediction_id INTEGER, 
	week_start DATE NOT NULL, 
	week_end DATE NOT NULL, 
	total_planned_minutes INTEGER NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	config JSON NOT NULL, 
	generated_at DATETIME NOT NULL, 
	CONSTRAINT pk_study_plans PRIMARY KEY (id), 
	CONSTRAINT fk_study_plans_student_id_student_profiles FOREIGN KEY(student_id) REFERENCES student_profiles (id) ON DELETE CASCADE, 
	CONSTRAINT fk_study_plans_prediction_id_predictions FOREIGN KEY(prediction_id) REFERENCES predictions (id) ON DELETE SET NULL, 
	CONSTRAINT ck_study_plans_plan_status CHECK (status IN ('active', 'archived'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_study_plans_student_start ON study_plans (student_id, week_start);

CREATE TABLE study_records (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_subject_id INTEGER NOT NULL, 
	studied_on DATE NOT NULL, 
	minutes INTEGER NOT NULL, 
	source VARCHAR(13) NOT NULL, 
	topic_id INTEGER, 
	note VARCHAR(200) NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_study_records PRIMARY KEY (id), 
	CONSTRAINT ck_study_records_minutes_range CHECK (minutes > 0 AND minutes <= 960), 
	CONSTRAINT fk_study_records_student_subject_id_student_subjects FOREIGN KEY(student_subject_id) REFERENCES student_subjects (id) ON DELETE CASCADE, 
	CONSTRAINT ck_study_records_study_source CHECK (source IN ('manual', 'plan_task')), 
	CONSTRAINT fk_study_records_topic_id_topics FOREIGN KEY(topic_id) REFERENCES topics (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_study_records_ss_date ON study_records (student_subject_id, studied_on);

CREATE TABLE subject_predictions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	prediction_id INTEGER NOT NULL, 
	subject_id INTEGER NOT NULL, 
	predicted_score FLOAT NOT NULL, 
	interval_low FLOAT NOT NULL, 
	interval_high FLOAT NOT NULL, 
	pass_probability FLOAT NOT NULL, 
	risk_level VARCHAR(10) NOT NULL, 
	priority_score FLOAT NOT NULL, 
	priority_rank INTEGER NOT NULL, 
	base_value FLOAT, 
	data_completeness FLOAT NOT NULL, 
	features JSON NOT NULL, 
	flags JSON NOT NULL, 
	CONSTRAINT pk_subject_predictions PRIMARY KEY (id), 
	CONSTRAINT fk_subject_predictions_prediction_id_predictions FOREIGN KEY(prediction_id) REFERENCES predictions (id) ON DELETE CASCADE, 
	CONSTRAINT fk_subject_predictions_subject_id_subjects FOREIGN KEY(subject_id) REFERENCES subjects (id) ON DELETE CASCADE, 
	CONSTRAINT ck_subject_predictions_risk_level CHECK (risk_level IN ('low', 'medium', 'high'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_subject_predictions_prediction_id ON subject_predictions (prediction_id);
CREATE INDEX ix_subject_predictions_subject_id ON subject_predictions (subject_id);

CREATE TABLE weekly_reports (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_id INTEGER NOT NULL, 
	week_start DATE NOT NULL, 
	week_end DATE NOT NULL, 
	prediction_id INTEGER, 
	content JSON NOT NULL, 
	generated_at DATETIME NOT NULL, 
	CONSTRAINT pk_weekly_reports PRIMARY KEY (id), 
	CONSTRAINT uq_weekly_reports_student_id_week_start UNIQUE (student_id, week_start), 
	CONSTRAINT fk_weekly_reports_student_id_student_profiles FOREIGN KEY(student_id) REFERENCES student_profiles (id) ON DELETE CASCADE, 
	CONSTRAINT fk_weekly_reports_prediction_id_predictions FOREIGN KEY(prediction_id) REFERENCES predictions (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_weekly_reports_student_id ON weekly_reports (student_id);

CREATE TABLE notification_outbox (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	alert_id INTEGER, 
	channel VARCHAR(12) NOT NULL, 
	recipient VARCHAR(255) NOT NULL, 
	subject VARCHAR(200) NOT NULL, 
	body TEXT NOT NULL, 
	status VARCHAR(11) NOT NULL, 
	error TEXT NOT NULL, 
	sent_at DATETIME, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_notification_outbox PRIMARY KEY (id), 
	CONSTRAINT fk_notification_outbox_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	CONSTRAINT fk_notification_outbox_alert_id_alerts FOREIGN KEY(alert_id) REFERENCES alerts (id) ON DELETE SET NULL, 
	CONSTRAINT ck_notification_outbox_notification_channel CHECK (channel IN ('email', 'whatsapp')), 
	CONSTRAINT ck_notification_outbox_notification_status CHECK (status IN ('pending', 'sent', 'logged', 'failed'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_notification_outbox_user_id ON notification_outbox (user_id);

CREATE TABLE prediction_explanations (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	subject_prediction_id INTEGER NOT NULL, 
	feature VARCHAR(40) NOT NULL, 
	value FLOAT, 
	contribution FLOAT NOT NULL, 
	`rank` INTEGER NOT NULL, 
	CONSTRAINT pk_prediction_explanations PRIMARY KEY (id), 
	CONSTRAINT fk_pred_expl_subject_prediction_id FOREIGN KEY(subject_prediction_id) REFERENCES subject_predictions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_prediction_explanations_subject_prediction_id ON prediction_explanations (subject_prediction_id);

CREATE TABLE study_plan_tasks (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	plan_id INTEGER NOT NULL, 
	subject_id INTEGER NOT NULL, 
	topic_id INTEGER, 
	title VARCHAR(200) NOT NULL, 
	task_type VARCHAR(14) NOT NULL, 
	scheduled_date DATE NOT NULL, 
	duration_minutes INTEGER NOT NULL, 
	status VARCHAR(13) NOT NULL, 
	completed_at DATETIME, 
	position INTEGER NOT NULL, 
	is_custom BOOL NOT NULL, 
	study_record_id INTEGER, 
	rationale TEXT NOT NULL, 
	updated_at DATETIME NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_study_plan_tasks PRIMARY KEY (id), 
	CONSTRAINT ck_study_plan_tasks_duration_range CHECK (duration_minutes BETWEEN 10 AND 480), 
	CONSTRAINT fk_study_plan_tasks_plan_id_study_plans FOREIGN KEY(plan_id) REFERENCES study_plans (id) ON DELETE CASCADE, 
	CONSTRAINT fk_study_plan_tasks_subject_id_subjects FOREIGN KEY(subject_id) REFERENCES subjects (id) ON DELETE CASCADE, 
	CONSTRAINT fk_study_plan_tasks_topic_id_topics FOREIGN KEY(topic_id) REFERENCES topics (id) ON DELETE SET NULL, 
	CONSTRAINT ck_study_plan_tasks_task_type CHECK (task_type IN ('learn', 'revise', 'practice', 'mock_test', 'assignment', 'custom')), 
	CONSTRAINT ck_study_plan_tasks_task_status CHECK (status IN ('pending', 'completed', 'skipped')), 
	CONSTRAINT fk_study_plan_tasks_study_record_id_study_records FOREIGN KEY(study_record_id) REFERENCES study_records (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_study_plan_tasks_plan_id ON study_plan_tasks (plan_id);
