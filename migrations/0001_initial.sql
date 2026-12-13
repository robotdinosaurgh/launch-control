PRAGMA foreign_keys=ON;

CREATE TABLE projects (id TEXT PRIMARY KEY, external_id TEXT, name TEXT NOT NULL, studio TEXT, engine TEXT, platforms_json TEXT, team_size INTEGER, stage TEXT, currency TEXT NOT NULL DEFAULT 'USD', budget_min_minor INTEGER, budget_max_minor INTEGER, budget_minor INTEGER, release_start_month TEXT, release_end_month TEXT, preferred_release_month TEXT, actual_release_date TEXT, north_star TEXT, settings_json TEXT, notes_json TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP, revision INTEGER DEFAULT 1, archived_at TEXT);

CREATE TABLE milestones (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, title TEXT NOT NULL, acceptance_criteria TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', target_month TEXT, target_date TEXT, actual_date TEXT, evidence TEXT, review_note TEXT, UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_milestones_project ON milestones(project_id,archived_at);

CREATE TABLE months (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, month TEXT NOT NULL, phase TEXT NOT NULL, objective TEXT NOT NULL, UNIQUE(project_id,month), UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_months_project ON months(project_id,archived_at);

CREATE TABLE recurrences (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, title TEXT NOT NULL, cadence TEXT NOT NULL, interval_days INTEGER, anchor_date TEXT, workstream TEXT, acceptance_criteria TEXT, UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_recurrences_project ON recurrences(project_id,archived_at);

CREATE TABLE tasks (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, title TEXT NOT NULL, description TEXT, workstream TEXT, priority TEXT NOT NULL DEFAULT 'P1' CHECK(priority IN ('P0','P1','P2','P3')), status TEXT NOT NULL DEFAULT 'not_started' CHECK(status IN ('not_started','in_progress','blocked','done','canceled')), planning_month TEXT, due_date TEXT, relative_days INTEGER, estimate_minutes INTEGER CHECK(estimate_minutes>=0), acceptance_criteria TEXT, completion_note TEXT, blocker TEXT, parent_id TEXT, milestone_id TEXT, recurrence_id TEXT, occurrence_key TEXT, pinned_rank INTEGER, FOREIGN KEY(project_id,parent_id) REFERENCES tasks(project_id,id), FOREIGN KEY(project_id,milestone_id) REFERENCES milestones(project_id,id), FOREIGN KEY(project_id,recurrence_id) REFERENCES recurrences(project_id,id), UNIQUE(project_id,recurrence_id,occurrence_key), UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_tasks_project ON tasks(project_id,archived_at);

CREATE TABLE events (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, title TEXT NOT NULL, start_date TEXT, end_date TEXT, start_utc TEXT, end_utc TEXT, timezone TEXT, relative_days INTEGER, kind TEXT, notes TEXT, UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_events_project ON events(project_id,archived_at);

CREATE TABLE allocations (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, category TEXT NOT NULL, amount_minor INTEGER NOT NULL CHECK(amount_minor>=0), UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_allocations_project ON allocations(project_id,archived_at);

CREATE TABLE expenses (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, date TEXT NOT NULL, vendor TEXT, category TEXT NOT NULL, amount_minor INTEGER NOT NULL, excluded INTEGER NOT NULL DEFAULT 0 CHECK(excluded IN (0,1)), purpose TEXT, original_currency TEXT, original_amount_minor INTEGER, conversion_note TEXT, UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_expenses_project ON expenses(project_id,archived_at);

CREATE TABLE assets (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, name TEXT NOT NULL, kind TEXT, path_hint TEXT, origin TEXT, model_version TEXT, source_url TEXT, license TEXT, rights_status TEXT NOT NULL DEFAULT 'unknown', attribution TEXT, review_note TEXT, provenance_json TEXT, UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_assets_project ON assets(project_id,archived_at);

CREATE TABLE risks (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, title TEXT NOT NULL, likelihood INTEGER CHECK(likelihood BETWEEN 1 AND 5), impact INTEGER CHECK(impact BETWEEN 1 AND 5), mitigation TEXT, trigger TEXT, owner TEXT, review_date TEXT, status TEXT, UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_risks_project ON risks(project_id,archived_at);

CREATE TABLE resources (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, title TEXT NOT NULL, body_markdown TEXT, source_url TEXT, source_date TEXT, filename TEXT, tags_json TEXT, UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_resources_project ON resources(project_id,archived_at);

CREATE TABLE resource_versions (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, resource_id TEXT NOT NULL, body_markdown TEXT NOT NULL, FOREIGN KEY(project_id,resource_id) REFERENCES resources(project_id,id), UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_resource_versions_project ON resource_versions(project_id,archived_at);

CREATE TABLE weekly_reviews (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, week_start TEXT NOT NULL, accomplishments TEXT, blockers TEXT, lessons TEXT, priorities_json TEXT, rest_plan TEXT, snapshot_json TEXT, UNIQUE(project_id,week_start), UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_weekly_reviews_project ON weekly_reviews(project_id,archived_at);

CREATE TABLE decisions (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, question TEXT NOT NULL, alternatives TEXT, rationale TEXT, decision TEXT, evidence TEXT, decision_date TEXT, revisit_date TEXT, supersedes_id TEXT, FOREIGN KEY(project_id,supersedes_id) REFERENCES decisions(project_id,id), UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_decisions_project ON decisions(project_id,archived_at);

CREATE TABLE campaigns (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, title TEXT NOT NULL, objective TEXT, start_date TEXT, end_date TEXT, status TEXT, UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_campaigns_project ON campaigns(project_id,archived_at);

CREATE TABLE content_items (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, title TEXT NOT NULL, campaign_id TEXT, concept TEXT, status TEXT, FOREIGN KEY(project_id,campaign_id) REFERENCES campaigns(project_id,id), UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_content_items_project ON content_items(project_id,archived_at);

CREATE TABLE posts (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, content_id TEXT NOT NULL, platform TEXT NOT NULL, scheduled_at TEXT, published_at TEXT, url TEXT, results_json TEXT, FOREIGN KEY(project_id,content_id) REFERENCES content_items(project_id,id), UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_posts_project ON posts(project_id,archived_at);

CREATE TABLE creators (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, name TEXT NOT NULL, platform TEXT, contact TEXT, fit_note TEXT, ai_policy TEXT DEFAULT 'unknown', policy_source TEXT, policy_checked_date TEXT, opted_out INTEGER DEFAULT 0, UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_creators_project ON creators(project_id,archived_at);

CREATE TABLE outreach (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, creator_id TEXT NOT NULL, date TEXT, channel TEXT, message TEXT, response TEXT, followup_date TEXT, FOREIGN KEY(project_id,creator_id) REFERENCES creators(project_id,id), UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_outreach_project ON outreach(project_id,archived_at);

CREATE TABLE playtests (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, build TEXT, tester_code TEXT, consent_note TEXT, hypothesis TEXT, observed TEXT, reported TEXT, duration_minutes INTEGER, replay INTEGER, rating INTEGER CHECK(rating BETWEEN 1 AND 5), session_date TEXT, UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_playtests_project ON playtests(project_id,archived_at);

CREATE TABLE issues (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, title TEXT NOT NULL, severity TEXT, reproduction TEXT, expected TEXT, actual TEXT, build TEXT, platform TEXT, status TEXT, verification TEXT, duplicate_id TEXT, FOREIGN KEY(project_id,duplicate_id) REFERENCES issues(project_id,id), UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_issues_project ON issues(project_id,archived_at);

CREATE TABLE feedback (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, source TEXT NOT NULL, source_id TEXT, url TEXT, received_at TEXT, build TEXT, language TEXT, original_text TEXT NOT NULL, author_label TEXT, visibility TEXT, content_hash TEXT, UNIQUE(project_id,source,source_id), UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_feedback_project ON feedback(project_id,archived_at);

CREATE TABLE analyses (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, feedback_id TEXT NOT NULL, provider TEXT, model_version TEXT, prompt_version TEXT, result_json TEXT NOT NULL, disposition TEXT, FOREIGN KEY(project_id,feedback_id) REFERENCES feedback(project_id,id), UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_analyses_project ON analyses(project_id,archived_at);

CREATE TABLE themes (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, title TEXT NOT NULL, description TEXT, status TEXT, UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_themes_project ON themes(project_id,archived_at);

CREATE TABLE metrics (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, metric TEXT NOT NULL, observed_date TEXT NOT NULL, value REAL, denominator REAL, unit TEXT NOT NULL, source TEXT NOT NULL, notes TEXT, UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_metrics_project ON metrics(project_id,archived_at);

CREATE TABLE release_checks (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, title TEXT NOT NULL, required INTEGER DEFAULT 1, status TEXT, evidence TEXT, waiver_note TEXT, milestone_id TEXT, FOREIGN KEY(project_id,milestone_id) REFERENCES milestones(project_id,id), UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_release_checks_project ON release_checks(project_id,archived_at);

CREATE TABLE time_sessions (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, task_id TEXT, started_at TEXT, ended_at TEXT, duration_minutes INTEGER CHECK(duration_minutes>=0), notes TEXT, FOREIGN KEY(project_id,task_id) REFERENCES tasks(project_id,id), UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_time_sessions_project ON time_sessions(project_id,archived_at);

CREATE TABLE attachments (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, sha256 TEXT NOT NULL, filename TEXT NOT NULL, mime TEXT, size_bytes INTEGER NOT NULL CHECK(size_bytes>=0), UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_attachments_project ON attachments(project_id,archived_at);

CREATE TABLE entity_links (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, from_type TEXT NOT NULL, from_id TEXT NOT NULL, to_type TEXT NOT NULL, to_id TEXT NOT NULL, relation TEXT NOT NULL, UNIQUE(project_id,from_type,from_id,to_type,to_id,relation), UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_entity_links_project ON entity_links(project_id,archived_at);

CREATE TABLE imports (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, digest TEXT NOT NULL, source_json TEXT NOT NULL, source_version TEXT, imported_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_imports_project ON imports(project_id,archived_at);

CREATE TABLE audit_events (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, external_id TEXT, source_namespace TEXT NOT NULL DEFAULT 'local', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, revision INTEGER NOT NULL DEFAULT 1, archived_at TEXT, action TEXT NOT NULL, entity_type TEXT, entity_id TEXT, detail_json TEXT, UNIQUE(project_id,id), UNIQUE(project_id,source_namespace,external_id));

CREATE INDEX idx_audit_events_project ON audit_events(project_id,archived_at);

CREATE TABLE task_dependencies (project_id TEXT NOT NULL, task_id TEXT NOT NULL, predecessor_id TEXT NOT NULL, waiver_note TEXT, PRIMARY KEY(project_id,task_id,predecessor_id), CHECK(task_id<>predecessor_id), FOREIGN KEY(project_id,task_id) REFERENCES tasks(project_id,id) ON DELETE CASCADE, FOREIGN KEY(project_id,predecessor_id) REFERENCES tasks(project_id,id) ON DELETE CASCADE);

CREATE TABLE feedback_themes (project_id TEXT NOT NULL, feedback_id TEXT NOT NULL, theme_id TEXT NOT NULL, PRIMARY KEY(project_id,feedback_id,theme_id), FOREIGN KEY(project_id,feedback_id) REFERENCES feedback(project_id,id) ON DELETE CASCADE, FOREIGN KEY(project_id,theme_id) REFERENCES themes(project_id,id) ON DELETE CASCADE);
