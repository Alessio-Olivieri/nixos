#define _GNU_SOURCE
#include "../common.h"
#include <assert.h>
#include <signal.h>
#include <stdlib.h>

static void response_case(const char *response, bool expected) {
	int pair[2];
	assert(socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, pair) == 0);
	struct ucred actual;
	assert(face_peer(pair[0], &actual) && actual.uid == getuid() && actual.pid == getpid());
	assert(face_send(pair[1], response));
	assert(face_receive(pair[0], FACE_ACCEPT) == expected);
	close(pair[0]);
	close(pair[1]);
}

int main(void) {
	alarm(10);
	response_case(FACE_ACCEPT, true);
	response_case(FACE_REJECT, false);
	response_case("", false);
	response_case("OK", false);
	response_case("OK\nOK\n", false);
	response_case("SUCCESS\n", false);
	int pair[2];
	assert(socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, pair) == 0);
	close(pair[1]);
	assert(!face_send(pair[0], FACE_REQUEST));
	assert(!face_receive(pair[0], FACE_ACCEPT));
	close(pair[0]);
	return EXIT_SUCCESS;
}
