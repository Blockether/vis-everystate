(ns vis-everystate.extension
  (:require [vis-everystate.core :as core]))

(defn- check
  [spec opts]
  (core/check spec opts))

(defn- diagram
  [spec opts]
  (core/diagram spec opts))

(defn- conform
  [spec trace opts]
  (core/conform spec trace opts))

(defn- pcal
  [spec opts]
  (core/pcal spec opts))
