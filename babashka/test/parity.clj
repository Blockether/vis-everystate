(require '[cheshire.core :as json]
         '[clojure.string :as str]
         '[vis.extension :as ext])

(defn- declared-tools []
  (load-file "extension.bb")
  (let [contract (json/parse-string (slurp "../vis-extension.json" :encoding "UTF-8") true)
        ns-name (symbol (get-in contract [:implementations :babashka :ns]))]
    (into {}
          (for [{:keys [id handler]} (:tools contract)
                :let [id (str/replace id "_" "-")
                      handler-var (ns-resolve ns-name (symbol (or handler id)))]]
            [(keyword id) handler-var]))))

(let [{:strs [workspace cases]} (json/parse-string (slurp *in*))
      tools (declared-tools)]
  (binding [ext/*host-call* (fn [op _]
                             (if (= :workspace-root op)
                               workspace
                               (throw (ex-info "Unexpected host service." {:op op}))))]
    (println
      (json/generate-string
        (mapv (fn [{:strs [tool args options]}]
                (let [f (get tools (keyword tool))
                      opts (update-keys options #(keyword (str/replace % "_" "-")))]
                  (try {:value (apply f (conj args opts))}
                       (catch Exception cause {:error (ex-message cause)}))))
              cases)))))
