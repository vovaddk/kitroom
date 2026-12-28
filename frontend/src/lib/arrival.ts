import { START_LOCATION, type Router } from 'vue-router'

let moved = false

/** Notices the first change of page after the site was opened. */
export function watchArrival(router: Router) {
  router.afterEach((_to, from) => {
    if (from !== START_LOCATION) moved = true
  })
}
/** Whether the person came from another page of this site. The browser announces the first page
 * itself, and there the keyboard has to start at the skip link. */
export const cameFromInside = () => moved
