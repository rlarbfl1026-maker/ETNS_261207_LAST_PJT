-- 퍼스트90 온보딩 앱 스키마 (models.py 에서 생성)

CREATE TABLE department (
	id SERIAL NOT NULL, 
	name TEXT NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);

CREATE TABLE onboarding_template (
	id SERIAL NOT NULL, 
	name TEXT NOT NULL, 
	target_type TEXT NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE employee (
	id SERIAL NOT NULL, 
	emp_no TEXT NOT NULL, 
	name TEXT NOT NULL, 
	department_id INTEGER, 
	position TEXT, 
	job_title TEXT, 
	hire_type TEXT NOT NULL, 
	hire_date DATE NOT NULL, 
	email TEXT, 
	phone TEXT, 
	manager_id INTEGER, 
	buddy_id INTEGER, 
	memo TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	updated_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_employee_hire_type CHECK (hire_type IN ('신입','경력','인턴')), 
	UNIQUE (emp_no), 
	FOREIGN KEY(department_id) REFERENCES department (id) ON DELETE SET NULL, 
	FOREIGN KEY(manager_id) REFERENCES employee (id) ON DELETE SET NULL, 
	FOREIGN KEY(buddy_id) REFERENCES employee (id) ON DELETE SET NULL
);
CREATE INDEX ix_employee_hire_date ON employee (hire_date);

CREATE TABLE template_item (
	id SERIAL NOT NULL, 
	template_id INTEGER NOT NULL, 
	title TEXT NOT NULL, 
	description TEXT, 
	phase TEXT NOT NULL, 
	owner_role TEXT NOT NULL, 
	start_offset INTEGER NOT NULL, 
	duration_days INTEGER NOT NULL, 
	sort_order INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_item_duration CHECK (duration_days >= 1), 
	CONSTRAINT ck_item_offset CHECK (start_offset <> 0), 
	FOREIGN KEY(template_id) REFERENCES onboarding_template (id) ON DELETE CASCADE
);

CREATE TABLE onboarding_task (
	id SERIAL NOT NULL, 
	employee_id INTEGER NOT NULL, 
	title TEXT NOT NULL, 
	description TEXT, 
	phase TEXT NOT NULL, 
	owner_role TEXT NOT NULL, 
	start_date DATE NOT NULL, 
	end_date DATE NOT NULL, 
	progress INTEGER NOT NULL, 
	status TEXT NOT NULL, 
	depends_on_id INTEGER, 
	sort_order INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_task_dates CHECK (end_date >= start_date), 
	CONSTRAINT ck_task_progress CHECK (progress BETWEEN 0 AND 100), 
	CONSTRAINT ck_task_status CHECK (status IN ('대기','진행중','완료')), 
	FOREIGN KEY(employee_id) REFERENCES employee (id) ON DELETE CASCADE, 
	FOREIGN KEY(depends_on_id) REFERENCES onboarding_task (id) ON DELETE SET NULL
);
CREATE INDEX ix_onboarding_task_employee_id ON onboarding_task (employee_id);

-- 앱은 Postgres 연결로 직접 접근한다. Supabase 공개 API(anon 키)로는 접근하지 못하게 RLS 를 켜 둔다.
alter table public.department enable row level security;
alter table public.onboarding_template enable row level security;
alter table public.employee enable row level security;
alter table public.template_item enable row level security;
alter table public.onboarding_task enable row level security;
