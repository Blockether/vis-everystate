(ns vis-everystate.extension
  (:require [vis-everystate.core :as core]))

(defn- tla--check
  [spec opts]
  (core/check spec opts))

(defn- tla--diagram
  [spec opts]
  (core/diagram spec opts))

(defn- tla--conform
  [spec trace opts]
  (core/conform spec trace opts))

(defn- tla--pcal
  [spec opts]
  (core/pcal spec opts))

(def vis-prompt
  "Use `tla` to check a design with TLA+ (everystate, in a separate process, no Java). Ask: can these steps happen in an order that breaks a promise?
Write the model, then `(tla/check spec)` (the `.cfg` with the same name is the default). Retell a failure from `story` in the terms of the code. Make one mutant fail on the same promise before you trust a pass.
Read the `formal-verification` skill before the first model of a session.
")

(defn- prompt
  [_env]
  ;; The runtime supplies this text in the bind reply.
  nil)
