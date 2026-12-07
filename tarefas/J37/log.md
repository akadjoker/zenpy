# J37 log

Branch `j37-estabilidade` from `origin/main` (bad91d1; J36 merged at 7d5a261).
Baseline before any change: release `./run_tests.sh` 260/260. Speed numbers of bad91d1 are in `build_release/speed_gate/`.
Every build and run: `systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 nice -n 19 ...`, `-j4`.

## Section 0

- 145 DONE: eef4b80 (`OP_ZIPNEXT`) cherry-picked as it was. `tools/speed_gate.sh main`: worst +0.11% (game_frame),
  every other program within ±0.04%. Release and `--bytecode` 262/262. tests/176, tests/177.
- 151 DONE. Proof that the fast store path never reaches a method name:
  - the three fast stores write only a name that is already a field of the receiver's class: `OP_SETFIELD_IDX` writes
    the slot the compiler gave `self.x` (a field of the compiled class, so of the receiver's class or a parent of it:
    a subclass repeats the parent's slots first); `OP_SETFIELD_IDXC` writes only when `k->field_names[idx] == name`;
    the by-name `OP_SETFIELD` writes only when its loop finds `name` in `klass->field_names`. Every other store goes to
    `instance_set_attr`, the only place that adds a field to a class at run time.
  - so it is enough that no class has a field named like one of its methods (own or inherited). Fields enter a class
    at: `OP_CLASSFIELD`/`_R` (compiler layout), `__class_open__` (unknown parent: copies the parent's slots, class
    variables), `instance_set_attr` (run time), `ClassBuilder::field` (host), the `.zbc` class reader. Methods enter at
    the class body's `OP_SETFIELD` on the unsealed class, `ClassBuilder::method`, the `.zbc` reader; after
    `OP_CLASSSEAL` a script class takes no method (`class '%s' is closed`).
  - checks: the compiler (sees the store and the method, a class variable and a method, a `def` over an inherited
    field); `OP_CLASSSEAL` (`class_field_hiding_method`, once per class: the parent from another file); the `.zbc`
    reader (same function); `instance_set_attr` before it adds a field. Native properties are left out (zen_bind's
    documented order: script field, property, method; test_node_engine `Wide.fov`).
  - `ClassBuilder::field` + a method of the same name is the host's own layout; left to section 1 (embedding).
- Found on the way (each a wrong value): `cb = self.handler` in a base whose `handler` only a subclass declares read
  `None` (the compiler made it a field slot; a call `self.label()` did too). Now a name that only a subclass of the
  file has as a method goes by name, and a call never registers a field. With the base in another file the compiler
  could not see it: there the class is refused when it is made (seal check), never a silent `None`.
- The compiler copied a live VM parent's field list unbounded into a 256-entry table and emitted `OP_CLASSFIELD` from a
  possibly null name: now only its compile-time slots (`< first_dynamic_field`), more than 256 -> open layout, nulls
  skipped. Also takes that class's methods into account (`class_has_method`).
- Fake engine: the 25 scenes that failed after the change set engine "properties" with `setattr` on nodes whose script
  class has a method of that name (`drive`, `name`, `get_node` from a phantom). `_e_set` skips them (J36 deleted them
  after the fact). 50/50 scenes and 8/8 own games equal to CPython again.
- Found, not fixed yet (section 1): `A.set(b)` with `b` of an unrelated class writes `A`'s slot into `b`
  (`b.b` becomes 1, CPython 0).
- Release and `--bytecode` 266/266. Speed gate: worst +0.11% (same as with 145 alone).
