-- SYNTHETIC DATA ONLY, for backup/restore and incident drills on a local stack.
-- Run as the postgres superuser against a disposable database. Two organizations so that the
-- restore check can prove tenant isolation survived.
BEGIN;
INSERT INTO app_user (id, issuer, subject, email, email_verified, display_name) VALUES
  ('00000000-0000-4000-8000-0000000000a1', 'drill', 'ana', 'ana.sintetica@example.com', true, 'Ana (sintético)'),
  ('00000000-0000-4000-8000-0000000000b1', 'drill', 'bruno', 'bruno.sintetico@example.com', true, 'Bruno (sintético)');
INSERT INTO organization (id, name) VALUES
  ('00000000-0000-4000-8000-00000000000a', 'Org Sintética A (drill)'),
  ('00000000-0000-4000-8000-00000000000b', 'Org Sintética B (drill)');
INSERT INTO membership (org_id, user_id, role) VALUES
  ('00000000-0000-4000-8000-00000000000a', '00000000-0000-4000-8000-0000000000a1', 'org_admin'),
  ('00000000-0000-4000-8000-00000000000b', '00000000-0000-4000-8000-0000000000b1', 'org_admin');
INSERT INTO system (id, org_id, name, criticality, data_classification) VALUES
  ('00000000-0000-4000-8000-0000000005a1', '00000000-0000-4000-8000-00000000000a', 'Checkout (sintético)', 'high', 'confidential'),
  ('00000000-0000-4000-8000-0000000005b1', '00000000-0000-4000-8000-00000000000b', 'Folha (sintético)', 'critical', 'restricted');
INSERT INTO asset (id, org_id, kind, external_id, name) VALUES
  ('00000000-0000-4000-8000-000000000aa1', '00000000-0000-4000-8000-00000000000a', 'repository', 'github:synthetic/checkout', 'checkout'),
  ('00000000-0000-4000-8000-000000000bb1', '00000000-0000-4000-8000-00000000000b', 'repository', 'github:synthetic/folha', 'folha');
INSERT INTO system_asset (org_id, system_id, asset_id, linked_by) VALUES
  ('00000000-0000-4000-8000-00000000000a', '00000000-0000-4000-8000-0000000005a1', '00000000-0000-4000-8000-000000000aa1', '00000000-0000-4000-8000-0000000000a1'),
  ('00000000-0000-4000-8000-00000000000b', '00000000-0000-4000-8000-0000000005b1', '00000000-0000-4000-8000-000000000bb1', '00000000-0000-4000-8000-0000000000b1');
INSERT INTO audit_event (org_id, actor, action, target, detail) VALUES
  ('00000000-0000-4000-8000-00000000000a', '00000000-0000-4000-8000-0000000000a1', 'drill.seed', 'org', '{"synthetic": true}'),
  ('00000000-0000-4000-8000-00000000000b', '00000000-0000-4000-8000-0000000000b1', 'drill.seed', 'org', '{"synthetic": true}');
COMMIT;
