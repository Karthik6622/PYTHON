-- Make a user an administrator (run in the Supabase SQL editor as the project owner; never from the app).
-- Replace the email. The user must have signed up and opened the app once.
insert into public.admin_roles (user_id)
select id from public.profiles where lower(email) = lower('your-admin-email@example.com')
on conflict do nothing;
