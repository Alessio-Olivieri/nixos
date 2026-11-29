/* Exercise the real admission functions; only the libsystemd observations are
 * replaced. The installed worker is compiled separately without these macros. */
#define sd_session_get_uid fake_session_get_uid
#define sd_session_is_active fake_session_is_active
#define sd_session_is_remote fake_session_is_remote
#define sd_session_get_type fake_session_get_type
#define sd_session_get_class fake_session_get_class
#define sd_session_get_desktop fake_session_get_desktop
#define sd_pid_get_owner_uid fake_pid_get_owner_uid
#define sd_pid_get_user_unit fake_pid_get_user_unit
#define sd_pid_get_session fake_pid_get_session
#define sd_uid_get_sessions fake_uid_get_sessions
#define main precision_worker_main
#include "../worker.c"
#undef main
#include <assert.h>

static int owner_error, unit_error, direct_result, session_count, list_error, desktop_error;
static uid_t owner_uid;
static const char *unit_name;
static const char *tested_desktop;
struct observed_session {
	uid_t uid;
	int active, remote;
	const char *type, *class, *desktop;
};
static struct observed_session observed[2];

static const struct observed_session *observation(const char *name) {
	return &observed[strcmp(name, "two") == 0 ? 1 : 0];
}
int fake_session_get_uid(const char *name, uid_t *uid) { *uid = observation(name)->uid; return 0; }
int fake_session_is_active(const char *name) { return observation(name)->active; }
int fake_session_is_remote(const char *name) { return observation(name)->remote; }
static int string_result(const char *value, char **result) {
	if (value == NULL) return -ENODATA;
	*result = strdup(value);
	return *result == NULL ? -ENOMEM : 0;
}
int fake_session_get_type(const char *name, char **value) { return string_result(observation(name)->type, value); }
int fake_session_get_class(const char *name, char **value) { return string_result(observation(name)->class, value); }
int fake_session_get_desktop(const char *name, char **value) {
	return desktop_error < 0 ? desktop_error : string_result(observation(name)->desktop, value);
}
int fake_pid_get_owner_uid(pid_t pid, uid_t *uid) { (void)pid; *uid = owner_uid; return owner_error; }
int fake_pid_get_user_unit(pid_t pid, char **value) {
	(void)pid;
	return unit_error < 0 ? unit_error : string_result(unit_name, value);
}
int fake_pid_get_session(pid_t pid, char **value) {
	(void)pid;
	return direct_result < 0 ? direct_result : string_result("one", value);
}
int fake_uid_get_sessions(uid_t uid, int active_only, char ***result) {
	assert(uid == account_uid && active_only == 0);
	if (list_error < 0) return list_error;
	*result = calloc((size_t)session_count + 1, sizeof(char *));
	assert(*result != NULL);
	for (int i = 0; i < session_count; ++i) (*result)[i] = strdup(i == 0 ? "one" : "two");
	return session_count;
}

static void reset(void) {
	owner_error = unit_error = list_error = desktop_error = 0;
	account_uid = 1001;
	owner_uid = account_uid;
	unit_name = FACE_LOCK_UNIT;
	direct_result = -ENODATA;
	session_count = 1;
	observed[0] = (struct observed_session){ account_uid, 1, 0, "wayland", "user", tested_desktop };
	observed[1] = observed[0];
}
static void expect(bool allowed) {
	char *session = admitted_session(getpid());
	assert((session != NULL) == allowed);
	if (session != NULL) assert(strcmp(session, "one") == 0);
	free(session);
}

static void check_admission_matrix(void) {
	reset(); expect(true);                         /* Normal systemd user-unit fallback. */
	direct_result = 0; expect(true);              /* Direct logind session. */
	reset(); owner_uid = 0; expect(false);
	reset(); owner_error = -EACCES; expect(false);
	reset(); unit_name = "other.service"; expect(false);
	reset(); unit_error = -ENODATA; expect(false);
	reset(); direct_result = -EACCES; expect(false); /* No fallback after unexpected error. */
	reset(); observed[0].uid = 0; expect(false);
	reset(); observed[0].active = 0; expect(false);
	reset(); observed[0].active = -ENODATA; expect(false);
	reset(); observed[0].remote = 1; expect(false);
	reset(); observed[0].remote = -ENODATA; expect(false);
	reset(); observed[0].type = "tty"; expect(false);
	reset(); observed[0].type = "x11"; expect(false);
	reset(); observed[0].type = NULL; expect(false);
	reset(); observed[0].class = "greeter"; expect(false);
	reset(); observed[0].class = "manager"; expect(false);
	reset(); observed[0].class = "background"; expect(false);
	reset(); observed[0].class = NULL; expect(false);
	reset(); observed[0].desktop = "gnome"; expect(false);
	reset(); observed[0].desktop = "niri:GNOME"; expect(false);
	reset(); desktop_error = -EACCES; expect(false);
	reset(); desktop_error = -ENOENT; expect(false);
	reset(); desktop_error = -EIO; expect(false);
	reset(); desktop_error = -ENOMEM; expect(false);
	reset(); session_count = 0; expect(false);
	reset(); list_error = -EACCES; expect(false);
	reset(); session_count = 2; expect(false);      /* Two matching sessions are ambiguous. */
	reset(); session_count = 2; observed[1].desktop = ""; expect(false);
	reset(); session_count = 2; observed[1].desktop = NULL; expect(false);
	reset(); session_count = 2; observed[1].active = 0; expect(true);
	reset(); direct_result = 0; observed[0].remote = 1; expect(false);
	reset(); account_uid = owner_uid = observed[0].uid = 1042; expect(true);
	reset(); account_uid = 1042; expect(false);      /* Frozen account UID must match peer/session. */
}

int main(void) {
	/* Missing optional desktop metadata must not bypass any other admission
	 * check. Exercise the same failure matrix for present, empty and absent. */
	const char *desktops[] = { "niri", "", NULL };
	for (size_t i = 0; i < sizeof(desktops) / sizeof(desktops[0]); ++i) {
		tested_desktop = desktops[i];
		check_admission_matrix();
	}
	return EXIT_SUCCESS;
}
