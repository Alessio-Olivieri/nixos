#define main precision_worker_main
#include "../worker.c"
#undef main
#include <assert.h>
#include <sys/wait.h>

static int auth_calls, session_calls, auth_status, session_mode;

static char *test_session(pid_t pid) {
	(void)pid;
	++session_calls;
	if (session_mode == 0 || (session_mode == 3 && session_calls > 1)) return NULL;
	return strdup(session_mode == 2 && session_calls > 1 ? "different" : "same-session");
}

static int test_auth(void) {
	++auth_calls;
	return auth_status;
}

static void check_case(const char *request, uid_t uid, int session, int auth,
		bool expected, int expected_auth_calls) {
	int pair[2];
	assert(socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, pair) == 0);
	assert(face_send(pair[0], request));
	auth_calls = session_calls = 0;
	session_mode = session;
	auth_status = auth;
	bool accepted = handle_connection(pair[1], uid, test_session, test_auth);
	assert(accepted == expected);
	assert(auth_calls == expected_auth_calls);
	assert(face_send(pair[1], accepted ? FACE_ACCEPT : FACE_REJECT));
	assert(face_receive(pair[0], expected ? FACE_ACCEPT : FACE_REJECT));
	close(pair[0]);
	close(pair[1]);
}

int main(void) {
	alarm(10);
	check_case(FACE_REQUEST, getuid(), 1, PAM_SUCCESS, true, 1);
	check_case("", getuid(), 1, PAM_SUCCESS, false, 0);
	check_case("AUTH", getuid(), 1, PAM_SUCCESS, false, 0);
	check_case("AUTH\nroot\n", getuid(), 1, PAM_SUCCESS, false, 0);
	check_case("AUTH root\n", getuid(), 1, PAM_SUCCESS, false, 0);
	check_case(FACE_REQUEST, getuid() == 0 ? 1 : 0, 1, PAM_SUCCESS, false, 0);
	check_case(FACE_REQUEST, getuid(), 0, PAM_SUCCESS, false, 0);
	check_case(FACE_REQUEST, getuid(), 1, PAM_AUTH_ERR, false, 1);
	check_case(FACE_REQUEST, getuid(), 1, PAM_AUTHINFO_UNAVAIL, false, 1);
	check_case(FACE_REQUEST, getuid(), 1, PAM_CONV_ERR, false, 1);
	check_case(FACE_REQUEST, getuid(), 1, PAM_ACCT_EXPIRED, false, 1);
	check_case(FACE_REQUEST, getuid(), 2, PAM_SUCCESS, false, 1);
	check_case(FACE_REQUEST, getuid(), 3, PAM_SUCCESS, false, 1);
	/* The privileged conversation must never accept a password/user prompt. */
	struct pam_message prompt = { .msg_style = PAM_PROMPT_ECHO_OFF, .msg = "Password" };
	const struct pam_message *message = &prompt;
	struct pam_response *response = NULL;
	assert(face_conversation(1, &message, &response, NULL) == PAM_CONV_ERR);
	assert(response == NULL);
	prompt.msg_style = PAM_PROMPT_ECHO_ON;
	assert(face_conversation(1, &message, &response, NULL) == PAM_CONV_ERR);
	prompt.msg_style = PAM_TEXT_INFO;
	assert(face_conversation(1, &message, &response, NULL) == PAM_SUCCESS);
	assert(response != NULL && response[0].resp == NULL);
	free(response);
	return EXIT_SUCCESS;
}
