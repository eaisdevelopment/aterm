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
int weston_seat_init_pointer(struct weston_seat *);
void notify_motion_absolute(struct weston_seat *, const struct timespec *, struct weston_coord_global);
void notify_button(struct weston_seat *, const struct timespec *, int32_t,
                   enum wl_pointer_button_state);
void notify_pointer_frame(struct weston_seat *);

struct keyboard_fixture {
    struct weston_seat seat;
    struct wl_listener destroy;
    struct wl_event_source *input;
    struct wl_event_source *pointer_input;
    int fd;
    int pointer_fd;
};

/* Optional native pointer input for clipboard tests: kind, x/button, y/state.
 * One fixed-size record is written atomically to a private local FIFO. */
static int read_pointer(int fd, uint32_t mask, void *data)
{
    struct keyboard_fixture *fixture = data;
    int32_t event[3];
    struct timespec now;

    if (!(mask & WL_EVENT_READABLE) || read(fd, event, sizeof event) != sizeof event)
        return 0;
    weston_compositor_get_time(&now);
    if (event[0] == 0 && event[1] >= 0 && event[2] >= 0)
        notify_motion_absolute(&fixture->seat, &now,
                               (struct weston_coord_global) { .c = { event[1], event[2] } });
    else if (event[0] == 1 && event[1] >= BTN_LEFT && event[1] <= BTN_MIDDLE &&
             (event[2] == 0 || event[2] == 1))
        notify_button(&fixture->seat, &now, event[1], event[2]);
    notify_pointer_frame(&fixture->seat);
    return 0;
}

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
    if (fixture->pointer_input)
        wl_event_source_remove(fixture->pointer_input);
    if (fixture->pointer_fd >= 0)
        close(fixture->pointer_fd);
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
    fixture->pointer_fd = -1;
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
    const char *pointer_fifo = getenv("ATERM_WESTON_POINTER_FIFO");
    if (pointer_fifo) {
        if (lstat(pointer_fifo, &attributes) < 0 || !S_ISFIFO(attributes.st_mode))
            goto release_input;
        fixture->pointer_fd = open(pointer_fifo, O_RDWR | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
        if (fixture->pointer_fd < 0 || weston_seat_init_pointer(&fixture->seat) < 0)
            goto release_input;
        fixture->pointer_input = wl_event_loop_add_fd(loop, fixture->pointer_fd,
                                    WL_EVENT_READABLE, read_pointer, fixture);
        if (!fixture->pointer_input)
            goto release_input;
    }
    if (!weston_compositor_add_destroy_listener_once(compositor, &fixture->destroy,
                                                     release_keyboard)) {
        goto release_input;
    }
    (void)argc;
    (void)argv;
    return 0;

release_input:
    if (fixture->pointer_input)
        wl_event_source_remove(fixture->pointer_input);
    if (fixture->pointer_fd >= 0)
        close(fixture->pointer_fd);
    wl_event_source_remove(fixture->input);
release_seat:
    weston_seat_release(&fixture->seat);
    close(fixture->fd);
free_fixture:
    free(fixture);
    return -1;
}
