#ifndef PRECISION_FACE_COMMON_H
#define PRECISION_FACE_COMMON_H

#include "config.h"
#include <errno.h>
#include <pwd.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

/* There is deliberately no username, command, password or token in this protocol. */
#define FACE_REQUEST "AUTH\n"
#define FACE_ACCEPT "OK\n"
#define FACE_REJECT "NO\n"

/* Resolve only the fixed account from the installed account database. NixOS may
 * preserve a UID allocated in persistent state while leaving users.*.uid null. */
static inline bool face_account(uid_t *uid) {
	struct passwd *account = getpwnam(FACE_USER);
	if (account == NULL || account->pw_uid == 0 || account->pw_name == NULL
			|| strcmp(account->pw_name, FACE_USER) != 0) return false;
	*uid = account->pw_uid;
	return true;
}

static inline bool face_account_matches(uid_t expected) {
	uid_t actual;
	return face_account(&actual) && actual == expected;
}

static inline bool face_send(int fd, const char *message) {
	size_t length = strlen(message), sent = 0;
	while (sent < length) {
		ssize_t n = send(fd, message + sent, length - sent, MSG_NOSIGNAL);
		if (n < 0 && errno == EINTR) continue;
		if (n <= 0) return false;
		sent += (size_t)n;
	}
	return shutdown(fd, SHUT_WR) == 0;
}

/* A frame must match exactly AND end. Truncated, extra and partial data fail. */
static inline bool face_receive(int fd, const char *expected) {
	char buffer[16];
	size_t used = 0, length = strlen(expected);
	if (length + 1 > sizeof(buffer)) return false;
	while (used <= length) {
		ssize_t n = recv(fd, buffer + used, length + 1 - used, 0);
		if (n < 0 && errno == EINTR) continue;
		if (n < 0) return false;
		if (n == 0) return used == length && memcmp(buffer, expected, length) == 0;
		used += (size_t)n;
	}
	return false;
}

static inline bool face_peer(int fd, struct ucred *credentials) {
	socklen_t size = sizeof(*credentials);
	return getsockopt(fd, SOL_SOCKET, SO_PEERCRED, credentials, &size) == 0
		&& size == sizeof(*credentials) && credentials->pid > 0;
}

#endif
