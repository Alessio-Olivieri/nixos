#define _GNU_SOURCE
#include "common.h"

#include <signal.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <sys/un.h>

static bool matches_env(const char *name, const char *expected) {
	const char *value = getenv(name);
	return value != NULL && strcmp(value, expected) == 0;
}

int main(int argc, char **argv) {
	(void)argv;
	/* Include account database lookups in the deadline as well as socket I/O. */
	signal(SIGALRM, SIG_DFL);
	alarm(12);
	/* This client is never privileged and is only a swaylock authentication rule. */
	uid_t account_uid;
	if (argc != 1 || !face_account(&account_uid)
			|| getuid() != account_uid || geteuid() != account_uid
			|| !matches_env("PAM_SERVICE", "swaylock")
			|| !matches_env("PAM_TYPE", "auth")
			|| !matches_env("PAM_USER", FACE_USER)) return EXIT_FAILURE;

	struct stat directory, socket_path;
	if (lstat(FACE_DIRECTORY, &directory) != 0 || !S_ISDIR(directory.st_mode)
			|| directory.st_uid != 0 || (directory.st_mode & 0022) != 0
			|| lstat(FACE_SOCKET, &socket_path) != 0 || !S_ISSOCK(socket_path.st_mode)
			|| socket_path.st_uid != 0) return EXIT_FAILURE;

	/* A stopped, missing, busy or hung broker falls through to normal PAM password. */
	int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
	if (fd < 0) return EXIT_FAILURE;
	struct sockaddr_un address = { .sun_family = AF_UNIX };
	if (strlen(FACE_SOCKET) >= sizeof(address.sun_path)) {
		close(fd);
		return EXIT_FAILURE;
	}
	memcpy(address.sun_path, FACE_SOCKET, strlen(FACE_SOCKET) + 1);
	struct ucred peer;
	bool success = connect(fd, (struct sockaddr *)&address, sizeof(address)) == 0
		&& face_peer(fd, &peer) && peer.uid == 0
		&& face_send(fd, FACE_REQUEST) && face_receive(fd, FACE_ACCEPT)
		&& face_account_matches(account_uid);
	close(fd);
	return success ? EXIT_SUCCESS : EXIT_FAILURE;
}
