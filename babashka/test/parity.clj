(require '[cheshire.core :as json]
         '[clojure.string :as str]
         '[vis-everystate.core]
         '[vis.extension :as ext])

(let [{:strs [workspace cases]} (json/parse-string (slurp *in*))]
  (binding [ext/*host-call* (fn [op _]
                             (if (= :workspace-root op)
                               workspace
                               (throw (ex-info "Unexpected host service." {:op op}))))]
    (println
      (json/generate-string
        (mapv (fn [{:strs [tool args options]}]
                (let [f (ns-resolve 'vis-everystate.core (symbol tool))
                      opts (update-keys options #(keyword (str/replace % "_" "-")))]
                  (try {:value (apply f (conj args opts))}
                       (catch Exception cause {:error (ex-message cause)}))))
              cases)))))
