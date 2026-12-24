// What someone made by hand and then switched away from, so that switching back brings it back.
//
// It is kept beside the settings object it belongs to, never sent to the controller. When a block
// is read again (after a reset, a restore, or a change made on the controller) its objects are
// new ones, so what was kept for the old ones is gone too, as it should be.

const kept = new WeakMap();

export function keep(owner, what, value) {
  kept.set(owner, { ...kept.get(owner), [what]: JSON.parse(JSON.stringify(value)) });
}

/** Hand back what was kept, once; undefined if nothing was. */
export function takeBack(owner, what) {
  const { [what]: value, ...rest } = kept.get(owner) || {};
  kept.set(owner, rest);
  return value;
}

export function forget(owner) {
  kept.delete(owner);
}
