#define _GNU_SOURCE
#include "common.h"

#include <poll.h>
#include <pwd.h>
#include <security/pam_appl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <systemd/sd-login.h>

typedef char *(*session_function)(pid_t);
typedef int (*auth_function)(void);
static uid_t account_uid;

static bool graphical_session(const char *session) {
	uid_t uid;
	char *type = NULL, *desktop = NULL, *class = NULL;
	bool allowed = sd_session_get_uid(session, &uid) >= 0 && uid == account_uid
		&& sd_session_is_active(session) > 0 && sd_session_is_remote(session) == 0
		&& sd_session_get_type(session, &type) >= 0 && strcmp(type, "wayland") == 0
		&& sd_session_get_class(session, &class) >= 0 && strcmp(class, "user") == 0;
	if (allowed) {
		/* GDM may leave logind's descriptive Desktop field unset. Identity is
		 * established by the fixed account and kernel-reported lock unit below;
		 * its checked dependencies bind it to niri.service. An explicit other
		 * desktop or an unexpected lookup error must still fail closed. */
		int result = sd_session_get_desktop(session, &desktop);
		allowed = result == -ENODATA || (result >= 0 && desktop != NULL
			&& (desktop[0] == '\0' || strcmp(desktop, "niri") == 0));
	}
	free(type);
	free(desktop);
	free(class);
	return allowed;
}

static char *admitted_session(pid_t pid) {
	uid_t owner;
	char *unit = NULL, *session = NULL;
	bool owner_ok = sd_pid_get_owner_uid(pid, &owner) >= 0 && owner == account_uid
		&& sd_pid_get_user_unit(pid, &unit) >= 0 && strcmp(unit, FACE_LOCK_UNIT) == 0;
	free(unit);
	if (!owner_ok) return NULL;

	int direct = sd_pid_get_session(pid, &session);
	if (direct >= 0) {
		if (graphical_session(session)) return session;
		free(session);
		return NULL;
	}
	if (direct != -ENODATA) return NULL;

	/* User units are normally outside the logind session scope. Bind the peer to
	 * the exact lock unit above, then require one unambiguous active local Niri
	 * session for its owner. Never infer identity from caller environment. */
	char **sessions = NULL;
	int count = sd_uid_get_sessions(account_uid, 0, &sessions);
	if (count < 0) return NULL;
	int matches = 0;
	for (int i = 0; i < count; ++i) {
		if (graphical_session(sessions[i])) {
			++matches;
			if (matches == 1) session = strdup(sessions[i]);
		}
		free(sessions[i]);
	}
	free(sessions);
	if (matches != 1) {
		free(session);
		return NULL;
	}
	return session;
}

static int face_conversation(int count, const struct pam_message **messages,
		struct pam_response **responses, void *data) {
	(void)data;
	if (count <= 0 || count > PAM_MAX_NUM_MSG || messages == NULL || responses == NULL)
		return PAM_CONV_ERR;
	for (int i = 0; i < count; ++i) {
		if (messages[i] == NULL || (messages[i]->msg_style != PAM_TEXT_INFO
				&& messages[i]->msg_style != PAM_ERROR_MSG)) return PAM_CONV_ERR;
	}
	/* No password conversation or sensitive diagnostic payload crosses the socket. */
	*responses = calloc((size_t)count, sizeof(struct pam_response));
	return *responses != NULL ? PAM_SUCCESS : PAM_BUF_ERR;
}

static int authenticate_face(void) {
	if (!face_account_matches(account_uid)) return PAM_USER_UNKNOWN;
	fputs("precision-niri-face: starting face authentication\n", stderr);
	struct pam_conv conversation = { .conv = face_conversation, .appdata_ptr = NULL };
	pam_handle_t *handle = NULL;
	int status = pam_start(FACE_PAM_SERVICE, FACE_USER, &conversation, &handle);
	if (status != PAM_SUCCESS) return status;
	status = pam_authenticate(handle, PAM_SILENT | PAM_DISALLOW_NULL_AUTHTOK);
	if (status == PAM_SUCCESS) status = pam_acct_mgmt(handle, PAM_SILENT);
	int ended = pam_end(handle, status);
	return status == PAM_SUCCESS && ended == PAM_SUCCESS && face_account_matches(account_uid)
		? PAM_SUCCESS : PAM_AUTH_ERR;
}

static bool pid_alive(int pidfd) {
	struct pollfd descriptor = { .fd = pidfd, .events = POLLIN };
	return poll(&descriptor, 1, 0) == 0;
}

static bool handle_connection(int fd, uid_t required_uid,
		session_function find_session, auth_function authenticate) {
	struct ucred peer;
	if (!face_peer(fd, &peer) || peer.uid != required_uid) return false;
	/* Pin the kernel's original socket peer before any blocking read. Looking up
	 * the numeric PID later could accidentally pin a replacement after PID reuse. */
	int pidfd = -1;
	socklen_t pidfd_size = sizeof(pidfd);
	if (getsockopt(fd, SOL_SOCKET, SO_PEERPIDFD, &pidfd, &pidfd_size) != 0
			|| pidfd_size != sizeof(pidfd) || pidfd < 0) return false;
	char *before = NULL, *after = NULL;
	bool success = pid_alive(pidfd) && face_receive(fd, FACE_REQUEST)
		&& pid_alive(pidfd) && (before = find_session(peer.pid)) != NULL
		&& authenticate() == PAM_SUCCESS && pid_alive(pidfd)
		&& (after = find_session(peer.pid)) != NULL && strcmp(before, after) == 0
		&& pid_alive(pidfd);
	free(before);
	free(after);
	close(pidfd);
	return success;
}

int main(int argc, char **argv) {
	(void)argv;
	if (argc != 1 || getuid() != 0 || geteuid() != 0) return EXIT_FAILURE;
	/* systemd starts this root worker, never a caller-selected command. */
	if (clearenv() != 0 || chdir("/") != 0) return EXIT_FAILURE;
	if (setenv("LANG", "C.UTF-8", 1) != 0) return EXIT_FAILURE;
	if (!face_account(&account_uid)) return EXIT_FAILURE;
	signal(SIGALRM, SIG_DFL);
	alarm(9);
	bool accepted = handle_connection(STDIN_FILENO, account_uid, admitted_session, authenticate_face)
		&& face_account_matches(account_uid);
	fputs(accepted ? "precision-niri-face: face authentication accepted\n"
		: "precision-niri-face: authentication request rejected\n", stderr);
	bool sent = face_send(STDIN_FILENO, accepted ? FACE_ACCEPT : FACE_REJECT);
	return accepted && sent ? EXIT_SUCCESS : EXIT_FAILURE;
}
