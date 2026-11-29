/* Exercise the real GTK4 parser and one live CSS provider, without a display.
 * Usage: gtk4-media-check WRAPPER LIGHT_CSS DARK_CSS
 * The wrapper must be produced by theme.gtk4_css(), not copied into this test. */
#include <gtk/gtk.h>
#include <stdio.h>
#include <string.h>

static unsigned int parse_errors;

static void parsing_error(GtkCssProvider *provider, GtkCssSection *section,
                         const GError *error, gpointer data) {
    (void)provider;
    (void)section;
    /* Catppuccin uses deprecated @define-color declarations that remain valid. */
    if (error->domain == GTK_CSS_PARSER_WARNING) return;
    fprintf(stderr, "%s: %s\n", (const char *)data, error->message);
    ++parse_errors;
}

static GtkCssProvider *load(const char *path, GtkInterfaceColorScheme scheme) {
    GtkCssProvider *provider = gtk_css_provider_new();
    g_signal_connect(provider, "parsing-error", G_CALLBACK(parsing_error), (gpointer)path);
    g_object_set(provider, "prefers-color-scheme", scheme, NULL);
    gtk_css_provider_load_from_path(provider, path);
    return provider;
}

int main(int argc, char **argv) {
    if (argc != 4) {
        fprintf(stderr, "Usage: %s WRAPPER LIGHT_CSS DARK_CSS\n", argv[0]);
        return 2;
    }
    GtkCssProvider *light = load(argv[2], GTK_INTERFACE_COLOR_SCHEME_LIGHT);
    GtkCssProvider *dark = load(argv[3], GTK_INTERFACE_COLOR_SCHEME_DARK);
    GtkCssProvider *live = load(argv[1], GTK_INTERFACE_COLOR_SCHEME_LIGHT);
    char *expected_light = gtk_css_provider_to_string(light);
    char *expected_dark = gtk_css_provider_to_string(dark);
    gboolean ok = strcmp(expected_light, expected_dark) != 0;
    if (!ok) fprintf(stderr, "The two reference stylesheets must differ\n");

    const GtkInterfaceColorScheme schemes[] = {
        GTK_INTERFACE_COLOR_SCHEME_LIGHT,
        GTK_INTERFACE_COLOR_SCHEME_DARK,
        GTK_INTERFACE_COLOR_SCHEME_LIGHT,
    };
    for (size_t i = 0; i < G_N_ELEMENTS(schemes); ++i) {
        g_object_set(live, "prefers-color-scheme", schemes[i], NULL);
        char *actual = gtk_css_provider_to_string(live);
        const char *expected = schemes[i] == GTK_INTERFACE_COLOR_SCHEME_DARK
            ? expected_dark : expected_light;
        if (strcmp(actual, expected) != 0) {
            fprintf(stderr, "Live provider differs from reference at step %zu\n", i + 1);
            ok = FALSE;
        }
        g_free(actual);
    }
    g_free(expected_light);
    g_free(expected_dark);
    g_object_unref(live);
    g_object_unref(dark);
    g_object_unref(light);
    if (parse_errors != 0) ok = FALSE;
    if (ok) puts("GTK4 media stylesheet: light -> dark -> light passed on one provider");
    return ok ? 0 : 1;
}
