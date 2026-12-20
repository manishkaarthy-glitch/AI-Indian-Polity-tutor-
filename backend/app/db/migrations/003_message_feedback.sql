-- Migration 003: Add message_feedback table for user thumbs up/down and mistake reports
CREATE TABLE IF NOT EXISTS message_feedback (
    id UUID PRIMARY KEY,
    message_id UUID NOT NULL UNIQUE REFERENCES chat_messages(id) ON DELETE CASCADE,
    rating VARCHAR(8) NOT NULL CHECK (rating IN ('up', 'down')),
    comment TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_message_feedback_message_id ON message_feedback(message_id);
CREATE INDEX IF NOT EXISTS idx_message_feedback_rating ON message_feedback(rating);

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.message_feedback TO polity_app;
