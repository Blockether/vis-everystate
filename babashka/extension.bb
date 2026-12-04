;; Generate vis-extension.json from a Vis checkout:
;; clojure -X com.blockether.vis.internal.extension.implementation/print-manifest!
;; Add :directory with the package path as an EDN string, and write stdout to vis-extension.json.

(ns vis-everystate.extension
  (:require [vis-everystate.core :as core]))

(defn- check
  "Explore every reachable state of `spec` and check its invariants and properties.

`passed` is True only when the search covered every state and found an initial
state. On a failure, `story` retells the counterexample one step per line with the
variables that changed, `trace` holds every state as plain data (sets and sequences
as lists), and `mermaid` draws it. Use `tla.diagram` for the whole state graph."
  [spec opts]
  (core/check spec opts))

(defn- diagram
  "Draw the reachable state graph of `spec` as a Mermaid state diagram.

Use it to review a workflow with the people who own it. For a large model, give
`variables` (for example `[\"phase\"]`) to draw one node per value combination."
  [spec opts]
  (core/diagram spec opts))

(defn- conform
  "Check that a recorded run of the real system is a behaviour of the model.

The first line is the initial state. Each next line is one step:
`{\"action\": \"Name\", \"state\": {...}}` with the values after the step. Variables
that a line omits are not constrained. `failed_line` names the first mismatch."
  [spec trace opts]
  (core/conform spec trace opts))

(defn- pcal
  "Translate the PlusCal algorithm in `spec` into TLA+ and update the file when `write`."
  [spec opts]
  (core/pcal spec opts))

{:vis/extension
 {:name "vis-everystate"
  :version "0.2.3"
  :description "Check TLA+ designs: verdicts, step-by-step stories, Mermaid state diagrams, and trace conformance."
  :category :tools
  :alias :tla
  :prompts {:python "Use `tla` to check a design with TLA+ (everystate, in process, no Java). Ask: can these steps happen in an order that breaks a promise?
Write the model, then `tla.check(spec)` (the `.cfg` with the same name is the default). Retell a failure from `story` in the terms of the code. Make one mutant fail on the same promise before you trust a pass.
Read the `formal-verification` skill before the first model of a session.
"
            :babashka "Use `tla` to check a design with TLA+ (everystate, in a separate process, no Java). Ask: can these steps happen in an order that breaks a promise?
Write the model, then `(tla/check spec)` (the `.cfg` with the same name is the default). Retell a failure from `story` in the terms of the code. Make one mutant fail on the same promise before you trust a pass.
Read the `formal-verification` skill before the first model of a session.
"}
  :settings []
  :env []
  :skills [{:path "skills/formal-verification" :settings false}]
  :implementations {:python {:entry "extension.py"}}
  :tools [{:id :check
           :fn #'check
           :tag :verification
           :parameters [{:name :spec :type :string :required true}
                        {:name :config
                         :type [:string :null]
                         :required false
                         :default nil}
                        {:name :deadlock
                         :type :boolean
                         :required false
                         :default true
                         :doc "Report a state where no step is enabled"}
                        {:name :workers
                         :type [:integer :null]
                         :required false
                         :default nil
                         :doc "Search threads; None uses one per core"}
                        {:name :diagram
                         :type :boolean
                         :required false
                         :default true
                         :doc "Draw the counterexample as Mermaid"}]
           :result {:type "object"
                    :properties {:passed {:type "boolean"}
                                 :status {:type "string"}
                                 :headline {:type "string"}
                                 :property {:type ["string" "null"]}
                                 :message {:type ["string" "null"]}
                                 :distinct {:type "integer"}
                                 :generated {:type "integer"}
                                 :depth {:type "integer"}
                                 :exhaustive {:type "boolean"}
                                 :vacuous {:type "boolean"}
                                 :duration_ms {:type "number"}
                                 :story {:type "array" :items {:type "string"}}
                                 :trace {:type "array"
                                         :items {:type "object"
                                                 :properties {:action {:type ["string"
                                                                              "null"]}
                                                              :state {:type "object"}}
                                                 :required ["action" "state"]
                                                 :additionalProperties false}}
                                 :loop_to {:type ["integer" "null"]}
                                 :mermaid {:type ["string" "null"]}
                                 :location {:type ["string" "null"]}
                                 :output {:type "array" :items {:type "string"}}}
                    :required ["passed"
                               "status"
                               "headline"
                               "property"
                               "message"
                               "distinct"
                               "generated"
                               "depth"
                               "exhaustive"
                               "vacuous"
                               "duration_ms"
                               "story"
                               "trace"
                               "loop_to"
                               "mermaid"
                               "location"
                               "output"]
                    :additionalProperties false}}
          {:id :diagram
           :fn #'diagram
           :parameters [{:name :spec :type :string :required true}
                        {:name :config
                         :type [:string :null]
                         :required false
                         :default nil}
                        {:name :variables
                         :type [:array :null]
                         :required false
                         :default nil
                         :doc "Group states by these variables"}
                        {:name :max-nodes :type :integer :required false :default 60}
                        {:name :direction
                         :type :string
                         :required false
                         :default "LR"
                         :doc "\"LR\" or \"TB\""}]
           :result {:type "object"
                    :properties {:mermaid {:type "string"}
                                 :states {:type "integer"}
                                 :edges {:type "integer"}
                                 :complete {:type "boolean"}
                                 :verdict {:type "object"
                                           :properties {:passed {:type "boolean"}
                                                        :status {:type "string"}
                                                        :headline {:type "string"}
                                                        :property {:type ["string"
                                                                          "null"]}
                                                        :message {:type ["string"
                                                                         "null"]}
                                                        :distinct {:type "integer"}
                                                        :generated {:type "integer"}
                                                        :depth {:type "integer"}
                                                        :exhaustive {:type "boolean"}
                                                        :vacuous {:type "boolean"}
                                                        :duration_ms {:type "number"}
                                                        :story {:type "array"
                                                                :items {:type "string"}}
                                                        :trace {:type "array"
                                                                :items {:type "object"
                                                                        :properties {:action {:type ["string"
                                                                                                     "null"]}
                                                                                     :state {:type "object"}}
                                                                        :required ["action"
                                                                                   "state"]
                                                                        :additionalProperties false}}
                                                        :loop_to {:type ["integer"
                                                                         "null"]}
                                                        :mermaid {:type ["string"
                                                                         "null"]}
                                                        :location {:type ["string"
                                                                          "null"]}
                                                        :output {:type "array"
                                                                 :items {:type "string"}}}
                                           :required ["passed"
                                                      "status"
                                                      "headline"
                                                      "property"
                                                      "message"
                                                      "distinct"
                                                      "generated"
                                                      "depth"
                                                      "exhaustive"
                                                      "vacuous"
                                                      "duration_ms"
                                                      "story"
                                                      "trace"
                                                      "loop_to"
                                                      "mermaid"
                                                      "location"
                                                      "output"]
                                           :additionalProperties false}}
                    :required ["mermaid" "states" "edges" "complete" "verdict"]
                    :additionalProperties false}}
          {:id :conform
           :fn #'conform
           :tag :verification
           :parameters [{:name :spec :type :string :required true}
                        {:name :trace
                         :type [:string :array]
                         :required true
                         :doc "A .jsonl path, its text, or a list of observations"}
                        {:name :config
                         :type [:string :null]
                         :required false
                         :default nil}
                        {:name :hidden
                         :type :integer
                         :required false
                         :default 0
                         :doc "Hidden steps allowed between two observations"}
                        {:name :stutter
                         :type :boolean
                         :required false
                         :default false
                         :doc "Allow observations that repeat the state"}]
           :result {:type "object"
                    :properties {:conforms {:type "boolean"}
                                 :status {:type "string"}
                                 :failed_line {:type ["integer" "null"]}
                                 :message {:type ["string" "null"]}
                                 :duration_ms {:type "number"}}
                    :required ["conforms"
                               "status"
                               "failed_line"
                               "message"
                               "duration_ms"]
                    :additionalProperties false}}
          {:id :pcal
           :fn #'pcal
           :tag :mutation
           :parameters [{:name :spec :type :string :required true}
                        {:name :write :type :boolean :required false :default true}]
           :result {:type "object"
                    :properties {:ok {:type "boolean"}
                                 :path {:type ["string" "null"]}
                                 :messages {:type "array" :items {:type "string"}}}
                    :required ["ok" "path" "messages"]
                    :additionalProperties false}}]}}
