/* Give the private headless Weston 13 instance a seat and evdev key input. */
#define _POSIX_C_SOURCE 200809L
#include <fcntl.h>
#include <linux/input-event-codes.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
#include <libweston/libweston.h>
#include <wayland-server.h>

/* The Weston 13 test backend uses these exported input functions. */
void weston_seat_init(struct weston_seat *, struct weston_compositor *, const char *);
void weston_seat_release(struct weston_seat *);
int weston_seat_init_keyboard(struct weston_seat *, struct xkb_keymap *);
void notify_key(struct weston_seat *, const struct timespec *, uint32_t,
                enum wl_keyboard_key_state, enum weston_key_state_update);

struct keyboard_fixture {
    struct weston_seat seat;
    struct wl_listener destroy;
    struct wl_event_source *input;
    int fd;
};

static int read_key(int fd, uint32_t mask, void *data)
{
    struct keyboard_fixture *fixture = data;
    uint32_t event;
    struct timespec now;

    if ((mask & WL_EVENT_READABLE) &&
        read(fd, &event, sizeof event) == sizeof event &&
        (event >> 1) <= KEY_MAX) {
        weston_compositor_get_time(&now);
        notify_key(&fixture->seat, &now, event >> 1, event & 1,
                   STATE_UPDATE_AUTOMATIC);
    }
    return 0;
}

static void release_keyboard(struct wl_listener *listener, void *data)
{
    struct keyboard_fixture *fixture = wl_container_of(listener, fixture, destroy);
    (void)data;
    wl_list_remove(&listener->link);
    wl_event_source_remove(fixture->input);
    weston_seat_release(&fixture->seat);
    close(fixture->fd);
    free(fixture);
}

WL_EXPORT int wet_module_init(struct weston_compositor *compositor,
                              int *argc, char *argv[])
{
    struct stat attributes;
    const char *fifo = getenv("ATERM_WESTON_KEY_FIFO");
    if (!fifo || lstat(fifo, &attributes) < 0 || !S_ISFIFO(attributes.st_mode))
        return -1;

    struct keyboard_fixture *fixture = calloc(1, sizeof *fixture);
    if (!fixture)
        return -1;
    fixture->fd = open(fifo, O_RDWR | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    if (fixture->fd < 0)
        goto free_fixture;

    weston_seat_init(&fixture->seat, compositor, "aterm-test-seat");
    if (weston_seat_init_keyboard(&fixture->seat, NULL) < 0)
        goto release_seat;

    struct wl_event_loop *loop = wl_display_get_event_loop(compositor->wl_display);
    fixture->input = wl_event_loop_add_fd(loop, fixture->fd, WL_EVENT_READABLE,
                                          read_key, fixture);
    if (!fixture->input)
        goto release_seat;
    if (!weston_compositor_add_destroy_listener_once(compositor, &fixture->destroy,
                                                     release_keyboard)) {
        wl_event_source_remove(fixture->input);
        goto release_seat;
    }
    (void)argc;
    (void)argv;
    return 0;

release_seat:
    weston_seat_release(&fixture->seat);
    close(fixture->fd);
free_fixture:
    free(fixture);
    return -1;
}
