#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>
#include <wayland-egl.h>
#include "layer.h"
#include "presentation.h"

enum { WIDTH = 1280, HEIGHT = 720, WARMUP = 120, MEASURE = 1800 };
static void check(int ok, const char *why) {
    if (!ok) { fprintf(stderr, "Stopped: %s\n", why); exit(1); }
}
static uint64_t mono(void) {
    struct timespec t;
    check(clock_gettime(CLOCK_MONOTONIC, &t) == 0, "monotonic clock");
    return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static struct wl_display *display;
static struct wl_compositor *compositor;
static struct zwlr_layer_shell_v1 *shell;
static struct wp_presentation *presentation;
static struct output { uint32_t id; struct wl_output *obj; char name[64]; } outputs[32], *target;
static unsigned nout, configured, frame_ready, outstanding;
static int expected_refresh;
static void geometry(void *d, struct wl_output *o, int32_t x, int32_t y, int32_t w, int32_t h,
                     int32_t s, const char *m, const char *n, int32_t t) {}
static void mode(void *d, struct wl_output *o, uint32_t f, int32_t w, int32_t h, int32_t r) {
    if (target && d == target && (f & WL_OUTPUT_MODE_CURRENT))
        check(w == 1920 && h == 1080 && r == expected_refresh, "target mode changed");
}
static void done(void *d, struct wl_output *o) {}
static void scale(void *d, struct wl_output *o, int32_t s) {}
static void name(void *d, struct wl_output *o, const char *s) {
    snprintf(((struct output *)d)->name, sizeof(outputs[0].name), "%s", s);
}
static void description(void *d, struct wl_output *o, const char *s) {}
static const struct wl_output_listener ol = {geometry, mode, done, scale, name, description};
static void clock_id(void *d, struct wp_presentation *p, uint32_t id) {
    fprintf(stderr, "wp_presentation clock_id=%u\n", id);
}
static const struct wp_presentation_listener pl = {clock_id};
static void global(void *d, struct wl_registry *r, uint32_t id, const char *s, uint32_t v) {
    if (!strcmp(s, "wl_compositor"))
        compositor = wl_registry_bind(r, id, &wl_compositor_interface, 1);
    else if (!strcmp(s, "zwlr_layer_shell_v1"))
        shell = wl_registry_bind(r, id, &zwlr_layer_shell_v1_interface, 1);
    else if (!strcmp(s, "wp_presentation")) {
        presentation = wl_registry_bind(r, id, &wp_presentation_interface, 1);
        wp_presentation_add_listener(presentation, &pl, NULL);
    } else if (!strcmp(s, "wl_output") && v >= 4) {
        check(nout < 32, "too many outputs");
        struct output *o = &outputs[nout++];
        o->id = id;
        o->obj = wl_registry_bind(r, id, &wl_output_interface, 4);
        wl_output_add_listener(o->obj, &ol, o);
    }
}
static void removed(void *d, struct wl_registry *r, uint32_t id) {
    if (target) check(id != target->id, "target removed");
    for (unsigned i = 0; i < nout; ++i)
        if (outputs[i].id == id) outputs[i].name[0] = 0;
}
static const struct wl_registry_listener rl = {global, removed};
static void configure(void *d, struct zwlr_layer_surface_v1 *l, uint32_t serial,
                      uint32_t w, uint32_t h) {
    check((!w || w == WIDTH) && (!h || h == HEIGHT), "unexpected layer dimensions");
    zwlr_layer_surface_v1_ack_configure(l, serial);
    configured = 1;
}
static void closed(void *d, struct zwlr_layer_surface_v1 *l) { check(0, "surface closed"); }
static const struct zwlr_layer_surface_v1_listener ll = {configure, closed};
static void frame(void *d, struct wl_callback *cb, uint32_t ms) {
    wl_callback_destroy(cb);
    frame_ready = 1;
}
static const struct wl_callback_listener fl = {frame};
struct sample { int id, on_target; uint64_t submit; };
static void sync_output(void *d, struct wp_presentation_feedback *f, struct wl_output *o) {
    check(o == target->obj, "presentation on a different output");
    ((struct sample *)d)->on_target = 1;
}
static void finish(struct sample *s, struct wp_presentation_feedback *f) {
    wp_presentation_feedback_destroy(f);
    free(s);
    --outstanding;
}
static void presented(void *d, struct wp_presentation_feedback *f, uint32_t hi, uint32_t lo,
                      uint32_t ns, uint32_t refresh, uint32_t sh, uint32_t sl, uint32_t flags) {
    struct sample *s = d;
    check(s->on_target, "no sync_output for presented frame");
    printf("%d,%"PRIu64",presented,%s,%"PRIu64",%u,%"PRIu64",%u\n", s->id, s->submit,
           target->name, (((uint64_t)hi << 32) + lo) * UINT64_C(1000000000) + ns,
           refresh, ((uint64_t)sh << 32) + sl, flags);
    finish(s, f);
}
static void discarded(void *d, struct wp_presentation_feedback *f) {
    struct sample *s = d;
    printf("%d,%"PRIu64",discarded,,,,,\n", s->id, s->submit);
    finish(s, f);
}
static const struct wp_presentation_feedback_listener pfl = {sync_output, presented, discarded};
static void dispatch(void) { check(wl_display_dispatch(display) >= 0, "Wayland disconnected"); }

int main(int argc, char **argv) {
    check(argc == 2 && (!strcmp(argv[1], "60000") || !strcmp(argv[1], "74973")), "expected mode in mHz");
    expected_refresh = atoi(argv[1]);
    alarm(80);
    display = wl_display_connect(NULL);
    check(display != NULL, "Wayland display");
    struct wl_registry *reg = wl_display_get_registry(display);
    wl_registry_add_listener(reg, &rl, NULL);
    check(wl_display_roundtrip(display) >= 0 && wl_display_roundtrip(display) >= 0, "registry");
    for (unsigned i = 0; i < nout; i++)
        if (!strcmp(outputs[i].name, "HDMI-A-1")) target = &outputs[i];
    check(target && compositor && shell && presentation, "missing target or protocol");
    struct wl_surface *surface = wl_compositor_create_surface(compositor);
    struct zwlr_layer_surface_v1 *layer = zwlr_layer_shell_v1_get_layer_surface(
        shell, surface, target->obj, ZWLR_LAYER_SHELL_V1_LAYER_TOP, "egl-hdmi-baseline");
    zwlr_layer_surface_v1_add_listener(layer, &ll, NULL);
    zwlr_layer_surface_v1_set_size(layer, WIDTH, HEIGHT);
    zwlr_layer_surface_v1_set_anchor(layer, ZWLR_LAYER_SURFACE_V1_ANCHOR_TOP |
                                            ZWLR_LAYER_SURFACE_V1_ANCHOR_RIGHT);
    zwlr_layer_surface_v1_set_margin(layer, 16, 16, 0, 0);
    zwlr_layer_surface_v1_set_keyboard_interactivity(layer, 0);
    struct wl_region *empty = wl_compositor_create_region(compositor);
    wl_surface_set_input_region(surface, empty);
    wl_region_destroy(empty);
    wl_surface_commit(surface);
    while (!configured) dispatch();

    EGLDisplay ed = eglGetPlatformDisplay(EGL_PLATFORM_WAYLAND_KHR, display, NULL);
    check(ed != EGL_NO_DISPLAY && eglInitialize(ed, NULL, NULL), "Wayland EGL initialization");
    const EGLint attr[] = {EGL_SURFACE_TYPE,EGL_WINDOW_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES2_BIT,
                           EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_NONE};
    EGLConfig cfg; EGLint count;
    check(eglChooseConfig(ed, attr, &cfg, 1, &count) && count == 1, "EGL config");
    const EGLint ca[] = {EGL_CONTEXT_CLIENT_VERSION,2,EGL_NONE};
    check(eglBindAPI(EGL_OPENGL_ES_API), "GLES API");
    EGLContext ctx = eglCreateContext(ed, cfg, EGL_NO_CONTEXT, ca);
    struct wl_egl_window *window = wl_egl_window_create(surface, WIDTH, HEIGHT);
    check(window && ctx != EGL_NO_CONTEXT, "native EGL window/context");
    EGLSurface es = eglCreatePlatformWindowSurface(ed, cfg, window, NULL);
    check(es != EGL_NO_SURFACE && eglMakeCurrent(ed, es, es, ctx), "window surface");
    const char *renderer = (const char *)glGetString(GL_RENDERER);
    fprintf(stderr, "EGL vendor=%s; GL renderer=%s; GL version=%s\n", eglQueryString(ed,EGL_VENDOR),
            renderer, glGetString(GL_VERSION));
    check(renderer && strstr(renderer, "Intel"), "expected ordinary Intel accelerated renderer");
    check(eglSwapInterval(ed, 1), "swap interval 1");
    puts("frame,submit_monotonic_ns,status,sync_output,presentation_ns,refresh_ns,sequence,flags");
    glEnable(GL_SCISSOR_TEST);
    for (int i = 0; i < WARMUP + MEASURE; i++) {
        if (i) while (!frame_ready) dispatch();
        frame_ready = 0;
        glScissor(0, 0, WIDTH, HEIGHT);
        glClearColor(.08f,.13f,.19f,1); glClear(GL_COLOR_BUFFER_BIT);
        int x = (i * 5) % (2 * (WIDTH - 96));
        if (x > WIDTH - 96) x = 2 * (WIDTH - 96) - x;
        glScissor(x, HEIGHT/4, 96, HEIGHT/2);
        glClearColor(.26f,.64f,.69f,1); glClear(GL_COLOR_BUFFER_BIT);
        if (i + 1 < WARMUP + MEASURE)
            wl_callback_add_listener(wl_surface_frame(surface), &fl, NULL);
        struct sample *s = calloc(1,sizeof(*s));
        check(s != NULL, "sample allocation");
        s->id = i; s->submit = mono();
        wp_presentation_feedback_add_listener(wp_presentation_feedback(presentation,surface), &pfl,s);
        ++outstanding;
        check(eglSwapBuffers(ed, es), "EGL swap");
    }
    while (outstanding) dispatch();
    eglMakeCurrent(ed, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
    eglDestroySurface(ed, es); eglDestroyContext(ed, ctx); eglTerminate(ed);
    wl_egl_window_destroy(window);
    zwlr_layer_surface_v1_destroy(layer); wl_surface_destroy(surface);
    check(wl_display_roundtrip(display) >= 0, "teardown roundtrip");
    wl_display_disconnect(display);
    fprintf(stderr, "Own layer and surface destroyed; teardown roundtrip complete.\n");
    return 0;
}
