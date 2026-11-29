-- AI DocMate PostgreSQL Schema & Row Level Security (RLS)
-- Compatible with Supabase PostgreSQL

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Profiles (extends auth.users)
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT 'citizen' CHECK (role IN ('citizen', 'staff', 'admin')),
    preferred_language TEXT NOT NULL DEFAULT 'en' CHECK (preferred_language IN ('en', 'hi', 'te', 'kn', 'ta', 'ml', 'bn', 'mr', 'gu', 'pa', 'ur', 'or', 'as')),
    phone_masked TEXT,
    privacy_consent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Staff Profiles (requires explicit admin approval before staff privileges activate)
CREATE TABLE IF NOT EXISTS public.staff_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID UNIQUE NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    department TEXT NOT NULL,
    office_location TEXT NOT NULL,
    employee_code_masked TEXT NOT NULL,
    approval_status TEXT NOT NULL DEFAULT 'pending' CHECK (approval_status IN ('pending', 'approved', 'rejected', 'suspended')),
    approved_by UUID REFERENCES public.profiles(id),
    approved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Source Registry (Official public service sources for RAG & citations)
CREATE TABLE IF NOT EXISTS public.source_registry (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    service_key TEXT NOT NULL,
    title TEXT NOT NULL,
    authority TEXT NOT NULL,
    official_url TEXT NOT NULL,
    category TEXT NOT NULL,
    last_verified_date DATE NOT NULL,
    is_sample_demo BOOLEAN NOT NULL DEFAULT FALSE,
    content_chunks JSONB NOT NULL DEFAULT '[]'::jsonb,
    conditions_exceptions TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Service Requirements (Official checklist rules per service & category)
CREATE TABLE IF NOT EXISTS public.service_requirements (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    service_key TEXT NOT NULL,
    application_type TEXT NOT NULL,
    requirement_code TEXT NOT NULL,
    document_name TEXT NOT NULL,
    mandatory BOOLEAN NOT NULL DEFAULT TRUE,
    accepted_doc_types TEXT[] NOT NULL DEFAULT '{}',
    why_required TEXT NOT NULL,
    eligibility_conditions TEXT,
    alternatives JSONB NOT NULL DEFAULT '[]'::jsonb,
    source_id UUID REFERENCES public.source_registry(id) ON DELETE SET NULL,
    UNIQUE(service_key, application_type, requirement_code)
);

-- 5. Documents (Private vault metadata; binaries live in private Supabase Storage bucket)
CREATE TABLE IF NOT EXISTS public.documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    file_name TEXT NOT NULL,
    storage_path TEXT NOT NULL UNIQUE,
    mime_type TEXT NOT NULL,
    file_size_bytes BIGINT NOT NULL,
    doc_category TEXT NOT NULL DEFAULT 'other',
    upload_status TEXT NOT NULL DEFAULT 'uploaded' CHECK (upload_status IN ('uploading', 'uploaded', 'failed')),
    processing_status TEXT NOT NULL DEFAULT 'pending' CHECK (processing_status IN ('pending', 'processing', 'processed', 'needs_manual_review', 'unreadable', 'failed')),
    processing_error TEXT,
    ocr_provider TEXT,
    raw_text_redacted TEXT,
    expiry_date DATE,
    user_confirmed BOOLEAN NOT NULL DEFAULT FALSE,
    consent_for_analysis BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. Extracted Fields (Structured metadata with masked sensitive identifiers)
CREATE TABLE IF NOT EXISTS public.extracted_fields (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    field_key TEXT NOT NULL,
    field_value_masked TEXT NOT NULL,
    is_sensitive BOOLEAN NOT NULL DEFAULT FALSE,
    confidence NUMERIC(4,3) NOT NULL DEFAULT 0.0,
    user_confirmed BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(document_id, field_key)
);

-- 7. Applications (Citizen or Staff-assisted service journeys)
CREATE TABLE IF NOT EXISTS public.applications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    assisted_by_staff_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    service_key TEXT NOT NULL DEFAULT 'passport',
    application_type TEXT NOT NULL DEFAULT 'fresh',
    applicant_category TEXT NOT NULL DEFAULT 'adult',
    status TEXT NOT NULL DEFAULT 'in_progress' CHECK (status IN ('draft', 'in_progress', 'ready_for_portal', 'escalated', 'archived')),
    current_step_index INTEGER NOT NULL DEFAULT 1,
    readiness_score INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Application Documents (Matched requirements for a specific application)
CREATE TABLE IF NOT EXISTS public.application_documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    application_id UUID NOT NULL REFERENCES public.applications(id) ON DELETE CASCADE,
    requirement_id UUID REFERENCES public.service_requirements(id) ON DELETE SET NULL,
    requirement_code TEXT NOT NULL,
    document_id UUID REFERENCES public.documents(id) ON DELETE SET NULL,
    match_status TEXT NOT NULL CHECK (match_status IN (
        'available', 'needs_user_confirmation', 'missing',
        'potentially_outdated', 'unreadable', 'not_applicable', 'requires_official_verification'
    )),
    notes TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(application_id, requirement_code)
);

-- 9. Form Fields (Form Copilot state)
CREATE TABLE IF NOT EXISTS public.form_fields (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    application_id UUID NOT NULL REFERENCES public.applications(id) ON DELETE CASCADE,
    field_key TEXT NOT NULL,
    field_label TEXT NOT NULL,
    suggested_value TEXT,
    confirmed_value TEXT,
    source_document_id UUID REFERENCES public.documents(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'missing' CHECK (status IN ('suggested', 'confirmed', 'missing')),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(application_id, field_key)
);

-- 10. Progress Steps (8-step journey tracker)
CREATE TABLE IF NOT EXISTS public.progress_steps (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    application_id UUID NOT NULL REFERENCES public.applications(id) ON DELETE CASCADE,
    step_order INTEGER NOT NULL,
    step_key TEXT NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'in_progress', 'completed', 'blocked')),
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(application_id, step_key)
);

-- 11. Conversations & Messages
CREATE TABLE IF NOT EXISTS public.conversations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    application_id UUID REFERENCES public.applications(id) ON DELETE SET NULL,
    staff_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    preferred_language TEXT NOT NULL DEFAULT 'en',
    state_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES public.conversations(id) ON DELETE CASCADE,
    sender TEXT NOT NULL CHECK (sender IN ('user', 'assistant', 'system')),
    content TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    input_mode TEXT NOT NULL DEFAULT 'text' CHECK (input_mode IN ('voice', 'text')),
    citations JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 12. Citizen Consent Grants (Case-based permission for approved staff)
CREATE TABLE IF NOT EXISTS public.citizen_consent_grants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    citizen_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    staff_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    application_id UUID NOT NULL REFERENCES public.applications(id) ON DELETE CASCADE,
    granted BOOLEAN NOT NULL DEFAULT FALSE,
    granted_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,
    UNIQUE(citizen_id, staff_id, application_id)
);

-- 13. Audit Logs (Security & sensitive access tracking)
CREATE TABLE IF NOT EXISTS public.audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_user_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_documents_user_id ON public.documents(user_id);
CREATE INDEX IF NOT EXISTS idx_extracted_fields_doc_id ON public.extracted_fields(document_id);
CREATE INDEX IF NOT EXISTS idx_applications_user_id ON public.applications(user_id);
CREATE INDEX IF NOT EXISTS idx_conversations_user_id ON public.conversations(user_id);
CREATE INDEX IF NOT EXISTS idx_messages_conv_id ON public.messages(conversation_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_actor ON public.audit_logs(actor_user_id, created_at DESC);

-- ==========================================
-- ROW LEVEL SECURITY (RLS) POLICIES
-- ==========================================
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.staff_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.extracted_fields ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.applications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.application_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.form_fields ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.progress_steps ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.citizen_consent_grants ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.source_registry ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.service_requirements ENABLE ROW LEVEL SECURITY;

-- Profiles: users can read & update only their own profile
CREATE POLICY profiles_self_select ON public.profiles FOR SELECT USING (auth.uid() = id);
CREATE POLICY profiles_self_update ON public.profiles FOR UPDATE USING (auth.uid() = id);

-- Staff Profiles: staff can read their own record; only admins can approve
CREATE POLICY staff_self_select ON public.staff_profiles FOR SELECT USING (auth.uid() = user_id);

-- Public read for verified source registry & service requirements
CREATE POLICY sources_public_read ON public.source_registry FOR SELECT TO authenticated USING (true);
CREATE POLICY requirements_public_read ON public.service_requirements FOR SELECT TO authenticated USING (true);

-- Documents: strict owner-only access (or explicit active consent grant for approved staff)
CREATE POLICY documents_owner_all ON public.documents FOR ALL USING (auth.uid() = user_id);
CREATE POLICY documents_consented_staff_select ON public.documents FOR SELECT USING (
    EXISTS (
        SELECT 1 FROM public.citizen_consent_grants cg
        JOIN public.staff_profiles sp ON sp.user_id = auth.uid()
        WHERE cg.citizen_id = documents.user_id
          AND cg.staff_id = auth.uid()
          AND cg.granted = TRUE
          AND cg.revoked_at IS NULL
          AND sp.approval_status = 'approved'
    )
);

-- Extracted fields: owner-only
CREATE POLICY extracted_fields_owner_all ON public.extracted_fields FOR ALL USING (auth.uid() = user_id);

-- Applications: owner or consented approved staff
CREATE POLICY applications_owner_all ON public.applications FOR ALL USING (auth.uid() = user_id);
CREATE POLICY applications_staff_select ON public.applications FOR SELECT USING (
    EXISTS (
        SELECT 1 FROM public.citizen_consent_grants cg
        JOIN public.staff_profiles sp ON sp.user_id = auth.uid()
        WHERE cg.application_id = applications.id
          AND cg.staff_id = auth.uid()
          AND cg.granted = TRUE
          AND cg.revoked_at IS NULL
          AND sp.approval_status = 'approved'
    )
);

-- Application documents, form fields, progress steps: via application ownership
CREATE POLICY app_docs_owner_all ON public.application_documents FOR ALL USING (
    EXISTS (SELECT 1 FROM public.applications a WHERE a.id = application_id AND a.user_id = auth.uid())
);
CREATE POLICY form_fields_owner_all ON public.form_fields FOR ALL USING (
    EXISTS (SELECT 1 FROM public.applications a WHERE a.id = application_id AND a.user_id = auth.uid())
);
CREATE POLICY progress_steps_owner_all ON public.progress_steps FOR ALL USING (
    EXISTS (SELECT 1 FROM public.applications a WHERE a.id = application_id AND a.user_id = auth.uid())
);

-- Conversations & Messages: owner-only
CREATE POLICY conversations_owner_all ON public.conversations FOR ALL USING (auth.uid() = user_id);
CREATE POLICY messages_owner_all ON public.messages FOR ALL USING (
    EXISTS (SELECT 1 FROM public.conversations c WHERE c.id = conversation_id AND c.user_id = auth.uid())
);

-- Consent Grants: citizen manages their own grants; staff can view grants given to them
CREATE POLICY consent_citizen_all ON public.citizen_consent_grants FOR ALL USING (auth.uid() = citizen_id);
CREATE POLICY consent_staff_select ON public.citizen_consent_grants FOR SELECT USING (auth.uid() = staff_id);

-- Audit Logs: users can view only their own audit events (inserts done by backend service role)
CREATE POLICY audit_logs_self_select ON public.audit_logs FOR SELECT USING (auth.uid() = actor_user_id);

-- Storage bucket setup (run in Supabase SQL editor)
-- INSERT INTO storage.buckets (id, name, public) VALUES ('docmate-private-vault', 'docmate-private-vault', false)
-- ON CONFLICT (id) DO NOTHING;
