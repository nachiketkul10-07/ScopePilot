-- ScopePilot Cloudflare D1 (SQLite) Schema
-- Auto-generated from app.db.base.Base.metadata (exact parity with Alembic 0001-0005)
-- Do NOT include DROP TABLE statements here.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS login_attempts (
	id INTEGER NOT NULL, 
	email_hash VARCHAR(64) NOT NULL, 
	ip_hash VARCHAR(64) NOT NULL, 
	succeeded BOOLEAN NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_login_attempts PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS users (
	id CHAR(32) NOT NULL, 
	email VARCHAR(320) NOT NULL, 
	password_hash TEXT NOT NULL, 
	daily_ai_limit INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_users PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS ai_usage_daily (
	user_id CHAR(32) NOT NULL, 
	usage_date DATE NOT NULL, 
	call_count INTEGER NOT NULL, 
	tokens_used INTEGER NOT NULL, 
	CONSTRAINT pk_ai_usage_daily PRIMARY KEY (user_id, usage_date), 
	CONSTRAINT fk_ai_usage_daily_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS projects (
	id CHAR(32) NOT NULL, 
	owner_id CHAR(32) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	profile_key VARCHAR(32), 
	version INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	CONSTRAINT pk_projects PRIMARY KEY (id), 
	CONSTRAINT ck_projects_valid_profile_key CHECK (profile_key IS NULL OR profile_key IN ('ecommerce', 'booking', 'education_portal')), 
	CONSTRAINT fk_projects_owner_id_users FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sessions (
	id CHAR(32) NOT NULL, 
	user_id CHAR(32) NOT NULL, 
	token_hash VARCHAR(64) NOT NULL, 
	expires_at DATETIME NOT NULL, 
	revoked_at DATETIME, 
	created_at DATETIME NOT NULL, 
	last_seen_at DATETIME NOT NULL, 
	CONSTRAINT pk_sessions PRIMARY KEY (id), 
	CONSTRAINT fk_sessions_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS audit_events (
	id CHAR(32) NOT NULL, 
	owner_id CHAR(32) NOT NULL, 
	project_id CHAR(32), 
	entity_type VARCHAR(64) NOT NULL, 
	entity_id CHAR(32), 
	action VARCHAR(64) NOT NULL, 
	metadata_json JSON NOT NULL, 
	request_id_header VARCHAR(64), 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_audit_events PRIMARY KEY (id), 
	CONSTRAINT fk_audit_events_owner_id_users FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE, 
	CONSTRAINT fk_audit_events_project_id_projects FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS brief_drafts (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	owner_id CHAR(32) NOT NULL, 
	sections_json JSON NOT NULL, 
	deliverables_json JSON NOT NULL, 
	acceptance_criteria_json JSON NOT NULL, 
	markdown_cache TEXT NOT NULL, 
	version INTEGER NOT NULL, 
	updated_at DATETIME NOT NULL, 
	CONSTRAINT pk_brief_drafts PRIMARY KEY (id), 
	CONSTRAINT uq_brief_drafts_project_id UNIQUE (project_id), 
	CONSTRAINT fk_brief_drafts_project_id_projects FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE, 
	CONSTRAINT fk_brief_drafts_owner_id_users FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS client_requests (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	owner_id CHAR(32) NOT NULL, 
	sequence_no INTEGER NOT NULL, 
	raw_text TEXT NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_client_requests PRIMARY KEY (id), 
	CONSTRAINT uq_client_requests_project_seq UNIQUE (project_id, sequence_no), 
	CONSTRAINT fk_client_requests_project_id_projects FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE, 
	CONSTRAINT fk_client_requests_owner_id_users FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS scope_baselines (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	owner_id CHAR(32) NOT NULL, 
	baseline_number INTEGER NOT NULL, 
	source_draft_version INTEGER NOT NULL, 
	snapshot_json JSON NOT NULL, 
	markdown TEXT NOT NULL, 
	change_summary TEXT, 
	approved_by CHAR(32), 
	approved_at DATETIME NOT NULL, 
	CONSTRAINT pk_scope_baselines PRIMARY KEY (id), 
	CONSTRAINT uq_baseline_project_number UNIQUE (project_id, baseline_number), 
	CONSTRAINT fk_scope_baselines_project_id_projects FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE, 
	CONSTRAINT fk_scope_baselines_owner_id_users FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE, 
	CONSTRAINT fk_scope_baselines_approved_by_users FOREIGN KEY(approved_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS jobs (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	owner_id CHAR(32) NOT NULL, 
	request_id CHAR(32), 
	job_type VARCHAR(40) NOT NULL, 
	idempotency_key VARCHAR(160) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	stage VARCHAR(40) NOT NULL, 
	attempt_count INTEGER NOT NULL, 
	max_attempts INTEGER NOT NULL, 
	run_after DATETIME NOT NULL, 
	locked_at DATETIME, 
	locked_by VARCHAR(120), 
	error_code VARCHAR(64), 
	error_message TEXT, 
	payload_json JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	finished_at DATETIME, 
	CONSTRAINT pk_jobs PRIMARY KEY (id), 
	CONSTRAINT ck_jobs_valid_job_status CHECK (status IN ('queued', 'running', 'succeeded', 'failed')), 
	CONSTRAINT ck_jobs_valid_job_type CHECK (job_type IN ('analyze_request', 'run_cdd', 'analyze_change')), 
	CONSTRAINT fk_jobs_project_id_projects FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE, 
	CONSTRAINT fk_jobs_owner_id_users FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE, 
	CONSTRAINT fk_jobs_request_id_client_requests FOREIGN KEY(request_id) REFERENCES client_requests (id) ON DELETE CASCADE, 
	CONSTRAINT uq_jobs_idempotency_key UNIQUE (idempotency_key)
);

CREATE TABLE IF NOT EXISTS ai_calls (
	id CHAR(32) NOT NULL, 
	job_id CHAR(32), 
	project_id CHAR(32) NOT NULL, 
	owner_id CHAR(32) NOT NULL, 
	stage VARCHAR(40) NOT NULL, 
	prompt_name VARCHAR(64) NOT NULL, 
	prompt_version VARCHAR(32) NOT NULL, 
	provider VARCHAR(32) NOT NULL, 
	model VARCHAR(80) NOT NULL, 
	input_tokens INTEGER NOT NULL, 
	output_tokens INTEGER NOT NULL, 
	latency_ms INTEGER NOT NULL, 
	attempt_no INTEGER NOT NULL, 
	outcome VARCHAR(32) NOT NULL, 
	error_code VARCHAR(64), 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_ai_calls PRIMARY KEY (id), 
	CONSTRAINT ck_ai_calls_valid_ai_outcome CHECK (outcome IN ('succeeded', 'repaired', 'invalid_output', 'timeout', 'rate_limited', 'error')), 
	CONSTRAINT fk_ai_calls_job_id_jobs FOREIGN KEY(job_id) REFERENCES jobs (id) ON DELETE SET NULL, 
	CONSTRAINT fk_ai_calls_project_id_projects FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE, 
	CONSTRAINT fk_ai_calls_owner_id_users FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS change_analyses (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	owner_id CHAR(32) NOT NULL, 
	baseline_id CHAR(32) NOT NULL, 
	request_id CHAR(32) NOT NULL, 
	job_id CHAR(32), 
	new_decision_ids_json JSON NOT NULL, 
	reopened_decision_ids_json JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_change_analyses PRIMARY KEY (id), 
	CONSTRAINT fk_change_analyses_project_id_projects FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE, 
	CONSTRAINT fk_change_analyses_owner_id_users FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE, 
	CONSTRAINT fk_change_analyses_baseline_id_scope_baselines FOREIGN KEY(baseline_id) REFERENCES scope_baselines (id) ON DELETE CASCADE, 
	CONSTRAINT fk_change_analyses_request_id_client_requests FOREIGN KEY(request_id) REFERENCES client_requests (id) ON DELETE CASCADE, 
	CONSTRAINT fk_change_analyses_job_id_jobs FOREIGN KEY(job_id) REFERENCES jobs (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS decisions (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	request_id CHAR(32) NOT NULL, 
	owner_id CHAR(32) NOT NULL, 
	job_id CHAR(32), 
	decision_text TEXT NOT NULL, 
	original_text TEXT NOT NULL, 
	options_json JSON NOT NULL, 
	why_it_matters TEXT NOT NULL, 
	affected_labels_json JSON NOT NULL, 
	blocking BOOLEAN NOT NULL, 
	basis VARCHAR(24) NOT NULL, 
	domain_rule_id VARCHAR(64), 
	priority VARCHAR(24) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	selected_answer TEXT, 
	answer_note TEXT, 
	answer_source VARCHAR(32), 
	validation_status VARCHAR(20) NOT NULL, 
	rejection_reason TEXT, 
	review_status VARCHAR(24) NOT NULL, 
	dismiss_reason TEXT, 
	is_user_edited BOOLEAN NOT NULL, 
	dedup_key VARCHAR(64) NOT NULL, 
	version INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	CONSTRAINT pk_decisions PRIMARY KEY (id), 
	CONSTRAINT uq_decisions_request_dedup UNIQUE (request_id, dedup_key), 
	CONSTRAINT ck_decisions_valid_decision_basis CHECK (basis IN ('ai_suggested', 'domain_rule', 'user_added')), 
	CONSTRAINT ck_decisions_valid_decision_priority CHECK (priority IN ('clarify_now', 'decide_later')), 
	CONSTRAINT ck_decisions_valid_decision_status CHECK (status IN ('open', 'resolved', 'reopened')), 
	CONSTRAINT ck_decisions_valid_decision_validation_status CHECK (validation_status IN ('accepted', 'critic_removed', 'rejected')), 
	CONSTRAINT ck_decisions_valid_decision_review_status CHECK (review_status IN ('pending', 'accepted', 'edited', 'dismissed', 'not_applicable')), 
	CONSTRAINT fk_decisions_project_id_projects FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE, 
	CONSTRAINT fk_decisions_request_id_client_requests FOREIGN KEY(request_id) REFERENCES client_requests (id) ON DELETE CASCADE, 
	CONSTRAINT fk_decisions_owner_id_users FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE, 
	CONSTRAINT fk_decisions_job_id_jobs FOREIGN KEY(job_id) REFERENCES jobs (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS findings (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	request_id CHAR(32) NOT NULL, 
	owner_id CHAR(32) NOT NULL, 
	job_id CHAR(32), 
	kind VARCHAR(32) NOT NULL, 
	certainty VARCHAR(16) NOT NULL, 
	statement TEXT NOT NULL, 
	original_statement TEXT NOT NULL, 
	is_user_edited BOOLEAN NOT NULL, 
	is_user_added BOOLEAN NOT NULL, 
	dedup_key VARCHAR(64) NOT NULL, 
	validation_status VARCHAR(16) NOT NULL, 
	rejection_reason TEXT, 
	review_status VARCHAR(16) NOT NULL, 
	version INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	CONSTRAINT pk_findings PRIMARY KEY (id), 
	CONSTRAINT uq_findings_request_dedup UNIQUE (request_id, dedup_key), 
	CONSTRAINT ck_findings_valid_finding_certainty CHECK (certainty IN ('confirmed', 'unclear', 'missing')), 
	CONSTRAINT ck_findings_valid_finding_validation_status CHECK (validation_status IN ('accepted', 'rejected')), 
	CONSTRAINT ck_findings_valid_finding_review_status CHECK (review_status IN ('pending', 'confirmed', 'edited', 'reclassified', 'rejected')), 
	CONSTRAINT fk_findings_project_id_projects FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE, 
	CONSTRAINT fk_findings_request_id_client_requests FOREIGN KEY(request_id) REFERENCES client_requests (id) ON DELETE CASCADE, 
	CONSTRAINT fk_findings_owner_id_users FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE, 
	CONSTRAINT fk_findings_job_id_jobs FOREIGN KEY(job_id) REFERENCES jobs (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS change_items (
	id CHAR(32) NOT NULL, 
	change_analysis_id CHAR(32) NOT NULL, 
	owner_id CHAR(32) NOT NULL, 
	change_type VARCHAR(24) NOT NULL, 
	baseline_ref TEXT, 
	summary TEXT NOT NULL, 
	quote_text TEXT, 
	start_offset INTEGER, 
	end_offset INTEGER, 
	validation_status VARCHAR(16) NOT NULL, 
	rejection_reason TEXT, 
	review_status VARCHAR(16) NOT NULL, 
	reopened_decision_id CHAR(32), 
	version INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	CONSTRAINT pk_change_items PRIMARY KEY (id), 
	CONSTRAINT ck_change_items_valid_change_type CHECK (change_type IN ('added', 'changed', 'removed', 'contradicting', 'no_change')), 
	CONSTRAINT ck_change_items_valid_change_validation_status CHECK (validation_status IN ('accepted', 'rejected')), 
	CONSTRAINT ck_change_items_valid_change_review_status CHECK (review_status IN ('pending', 'accepted', 'dismissed')), 
	CONSTRAINT fk_change_items_change_analysis_id_change_analyses FOREIGN KEY(change_analysis_id) REFERENCES change_analyses (id) ON DELETE CASCADE, 
	CONSTRAINT fk_change_items_owner_id_users FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE, 
	CONSTRAINT fk_change_items_reopened_decision_id_decisions FOREIGN KEY(reopened_decision_id) REFERENCES decisions (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS decision_triggers (
	id CHAR(32) NOT NULL, 
	decision_id CHAR(32) NOT NULL, 
	request_id CHAR(32) NOT NULL, 
	quote_text TEXT NOT NULL, 
	start_offset INTEGER NOT NULL, 
	end_offset INTEGER NOT NULL, 
	CONSTRAINT pk_decision_triggers PRIMARY KEY (id), 
	CONSTRAINT ck_decision_triggers_valid_offsets CHECK (start_offset >= 0 AND end_offset > start_offset), 
	CONSTRAINT fk_decision_triggers_decision_id_decisions FOREIGN KEY(decision_id) REFERENCES decisions (id) ON DELETE CASCADE, 
	CONSTRAINT fk_decision_triggers_request_id_client_requests FOREIGN KEY(request_id) REFERENCES client_requests (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS finding_quotes (
	id CHAR(32) NOT NULL, 
	finding_id CHAR(32) NOT NULL, 
	request_id CHAR(32) NOT NULL, 
	quote_text TEXT NOT NULL, 
	start_offset INTEGER NOT NULL, 
	end_offset INTEGER NOT NULL, 
	role VARCHAR(24) NOT NULL, 
	CONSTRAINT pk_finding_quotes PRIMARY KEY (id), 
	CONSTRAINT ck_finding_quotes_valid_quote_role CHECK (role IN ('primary', 'contradicting_a', 'contradicting_b')), 
	CONSTRAINT ck_finding_quotes_valid_offsets CHECK (start_offset >= 0 AND end_offset > start_offset), 
	CONSTRAINT fk_finding_quotes_finding_id_findings FOREIGN KEY(finding_id) REFERENCES findings (id) ON DELETE CASCADE, 
	CONSTRAINT fk_finding_quotes_request_id_client_requests FOREIGN KEY(request_id) REFERENCES client_requests (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS questions (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	owner_id CHAR(32) NOT NULL, 
	decision_id CHAR(32), 
	gap_finding_id CHAR(32), 
	dedup_key VARCHAR(64) NOT NULL, 
	prompt_text TEXT NOT NULL, 
	options_json JSON NOT NULL, 
	rank INTEGER NOT NULL, 
	is_top_three BOOLEAN NOT NULL, 
	selected_answer TEXT, 
	answer_detail TEXT, 
	confirmed_by_human BOOLEAN NOT NULL, 
	version INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	CONSTRAINT pk_questions PRIMARY KEY (id), 
	CONSTRAINT fk_questions_project_id_projects FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE, 
	CONSTRAINT fk_questions_owner_id_users FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE, 
	CONSTRAINT fk_questions_decision_id_decisions FOREIGN KEY(decision_id) REFERENCES decisions (id) ON DELETE SET NULL, 
	CONSTRAINT fk_questions_gap_finding_id_findings FOREIGN KEY(gap_finding_id) REFERENCES findings (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS work_items (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	owner_id CHAR(32) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	description TEXT NOT NULL, 
	source_finding_id CHAR(32), 
	is_user_added BOOLEAN NOT NULL, 
	version INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	CONSTRAINT pk_work_items PRIMARY KEY (id), 
	CONSTRAINT fk_work_items_project_id_projects FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE, 
	CONSTRAINT fk_work_items_owner_id_users FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE, 
	CONSTRAINT fk_work_items_source_finding_id_findings FOREIGN KEY(source_finding_id) REFERENCES findings (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS decision_work_item_links (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	owner_id CHAR(32) NOT NULL, 
	decision_id CHAR(32) NOT NULL, 
	work_item_id CHAR(32) NOT NULL, 
	link_basis VARCHAR(24) NOT NULL, 
	review_status VARCHAR(20) NOT NULL, 
	version INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	CONSTRAINT pk_decision_work_item_links PRIMARY KEY (id), 
	CONSTRAINT uq_link_decision_work_item UNIQUE (decision_id, work_item_id), 
	CONSTRAINT ck_decision_work_item_links_valid_link_basis CHECK (link_basis IN ('ai_suggested', 'domain_rule', 'user_added')), 
	CONSTRAINT ck_decision_work_item_links_valid_link_review_status CHECK (review_status IN ('unverified', 'verified', 'rejected')), 
	CONSTRAINT fk_decision_work_item_links_project_id_projects FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE, 
	CONSTRAINT fk_decision_work_item_links_owner_id_users FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE, 
	CONSTRAINT fk_decision_work_item_links_decision_id_decisions FOREIGN KEY(decision_id) REFERENCES decisions (id) ON DELETE CASCADE, 
	CONSTRAINT fk_decision_work_item_links_work_item_id_work_items FOREIGN KEY(work_item_id) REFERENCES work_items (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_login_attempts_ip_created ON login_attempts (ip_hash, created_at);
CREATE INDEX IF NOT EXISTS ix_login_attempts_email_created ON login_attempts (email_hash, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users (email);
CREATE INDEX IF NOT EXISTS ix_projects_owner_created ON projects (owner_id, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS ix_sessions_token_hash ON sessions (token_hash);
CREATE INDEX IF NOT EXISTS ix_sessions_expires_at ON sessions (expires_at);
CREATE INDEX IF NOT EXISTS ix_sessions_user_id ON sessions (user_id);
CREATE INDEX IF NOT EXISTS ix_audit_events_project_created ON audit_events (project_id, created_at);
CREATE INDEX IF NOT EXISTS ix_audit_events_owner_created ON audit_events (owner_id, created_at);
CREATE INDEX IF NOT EXISTS ix_client_requests_owner_project ON client_requests (owner_id, project_id);
CREATE INDEX IF NOT EXISTS ix_baselines_owner_project ON scope_baselines (owner_id, project_id);
CREATE INDEX IF NOT EXISTS ix_jobs_owner_project ON jobs (owner_id, project_id);
CREATE INDEX IF NOT EXISTS ix_jobs_status_run_after ON jobs (status, run_after);
CREATE INDEX IF NOT EXISTS ix_ai_calls_owner_created ON ai_calls (owner_id, created_at);
CREATE INDEX IF NOT EXISTS ix_ai_calls_job ON ai_calls (job_id);
CREATE INDEX IF NOT EXISTS ix_change_analyses_owner_project ON change_analyses (owner_id, project_id);
CREATE INDEX IF NOT EXISTS ix_decisions_owner_project ON decisions (owner_id, project_id);
CREATE INDEX IF NOT EXISTS ix_decisions_request_validation ON decisions (request_id, validation_status);
CREATE INDEX IF NOT EXISTS ix_findings_owner_project ON findings (owner_id, project_id);
CREATE INDEX IF NOT EXISTS ix_findings_request_validation ON findings (request_id, validation_status);
CREATE INDEX IF NOT EXISTS ix_change_items_analysis ON change_items (change_analysis_id);
CREATE INDEX IF NOT EXISTS ix_decision_triggers_decision ON decision_triggers (decision_id);
CREATE INDEX IF NOT EXISTS ix_finding_quotes_finding ON finding_quotes (finding_id);
CREATE INDEX IF NOT EXISTS ix_questions_owner_project ON questions (owner_id, project_id);
CREATE INDEX IF NOT EXISTS ix_work_items_owner_project ON work_items (owner_id, project_id);
CREATE INDEX IF NOT EXISTS ix_links_owner_project ON decision_work_item_links (owner_id, project_id);
