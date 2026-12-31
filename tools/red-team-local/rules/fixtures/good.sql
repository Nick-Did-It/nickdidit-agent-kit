-- Safe RLS patterns; zero rules in offline-rules.yaml should trigger here.
ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
CREATE POLICY invoices_owner ON invoices FOR SELECT USING (auth.uid() = owner_id);
