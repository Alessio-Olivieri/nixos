#define _GNU_SOURCE
#define getpwnam fake_getpwnam
#include "../common.h"
#include <assert.h>
#include <stdlib.h>

static struct passwd account;
static bool missing;

struct passwd *fake_getpwnam(const char *name) {
	assert(strcmp(name, FACE_USER) == 0); /* No caller-selected account lookup. */
	return missing ? NULL : &account;
}

int main(void) {
	uid_t resolved;
	account.pw_name = FACE_USER;
	account.pw_uid = 1001;
	assert(face_account(&resolved) && resolved == 1001);
	assert(face_account_matches(resolved));
	account.pw_uid = 1042; /* A persistent NixOS allocation need not be declared. */
	assert(face_account(&resolved) && resolved == 1042);
	assert(!face_account_matches(1001));
	assert(face_account_matches(1042));
	account.pw_uid = 0;
	assert(!face_account(&resolved));
	account.pw_uid = 1042;
	account.pw_name = "another-account";
	assert(!face_account(&resolved));
	account.pw_name = NULL;
	assert(!face_account(&resolved));
	account.pw_name = FACE_USER;
	missing = true;
	assert(!face_account(&resolved));
	assert(!face_account_matches(1042));
	return EXIT_SUCCESS;
}
