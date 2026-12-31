-- Intentional permissive RLS patterns; cwe-284-permissive-rls-sql must trigger here.
ALTER TABLE invoices DISABLE ROW LEVEL SECURITY;
CREATE POLICY invoices_all ON invoices FOR SELECT USING (true);
