-- Run after the required schema exists. Keep existing rows.
INSERT INTO review.demo_items (id, note)
VALUES (1, 'Synthetic review item')
ON CONFLICT (id) DO NOTHING;
