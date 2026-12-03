(ns vis-everystate.core
  "Check TLA+ with the extension's native backend."
  (:require [babashka.process :as process]
            [cheshire.core :as json]
            [clojure.java.io :as io]
            [clojure.string :as str]
            [vis.extension]))

(def ^:private wheel-version "0.4.9")

(defn- wheel-url []
  (let [os (str/lower-case (System/getProperty "os.name"))
        arch (System/getProperty "os.arch")
        platform (cond
                   (and (= os "mac os x") (= arch "aarch64")) "macosx_11_0_arm64"
                   (and (= os "linux") (= arch "aarch64")) "manylinux_2_35_aarch64"
                   (and (= os "linux") (= arch "amd64")) "manylinux_2_35_x86_64"
                   (and (str/starts-with? os "windows") (= arch "amd64")) "win_amd64")]
    (when-not platform
      (throw (ex-info (str "No everystate wheel for " os " " arch ".") {})))
    (str "https://github.com/Blockether/everystate/releases/download/python-v" wheel-version
         "/everystate-" wheel-version "-cp310-abi3-" platform ".whl")))

(defn- workspace-root []
  (when-let [get-root (resolve 'vis.extension/workspace-root)]
    (let [root (get-root)]
      (when (and (string? root) (.isAbsolute (io/file root))) root))))

(defn- run-backend [request]
  (let [script (.getAbsolutePath (io/file (io/resource "vis_everystate/worker.py")))
        argv ["uv" "--no-config" "run" "--no-project" "--managed-python" "--python" "3.12"
              "--with" (str "everystate @ " (wheel-url)) "python" "-I" "-X" "utf8" script]]
    ;; Only the fixed backend runs as a program. Models and options are data on stdin.
    ;; The Python implementation also runs the native checker inside the trusted extension.
    (try
      @(process/process argv {:in (json/generate-string request {:escape-non-ascii true})
                              :out :string :err :string :shutdown process/destroy-tree})
      (catch Exception cause
        (throw (ex-info "Cannot start the everystate backend. Install uv and put it on PATH." {} cause))))))

(defn- invoke [tool spec options]
  (let [root (or (workspace-root)
                 (throw (ex-info "The workspace SDK did not return an absolute path. Update Vis." {})))
        {:keys [exit out err]} (run-backend {:tool tool :workspace root :spec spec :options options})]
    (when-not (zero? exit)
      (throw (ex-info (str "Cannot provision or run the everystate backend. " (str/trim err)) {})))
    (let [reply (try (json/parse-string out)
                     (catch Exception cause
                       (throw (ex-info "The everystate backend returned invalid JSON." {} cause))))]
      (cond
        (string? (get reply "error")) (throw (ex-info (get reply "error") {}))
        (map? (get reply "value")) (get reply "value")
        :else (throw (ex-info "The everystate backend did not return a result." {}))))))

(defn check [spec options]
  (invoke "check" spec (select-keys options [:config :deadlock :workers :diagram])))

(defn diagram [spec options]
  (invoke "diagram" spec
          (-> (select-keys options [:config :variables :direction])
              (cond-> (contains? options :max-nodes) (assoc :max_nodes (:max-nodes options))))))

(defn conform [spec trace options]
  (invoke "conform" spec (assoc (select-keys options [:config :hidden :stutter]) :trace trace)))

(defn pcal [spec options]
  (invoke "pcal" spec (select-keys options [:write])))
