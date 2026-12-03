(ns vis-everystate.core-test
  (:require [cheshire.core :as json]
            [clojure.test :refer [deftest is run-tests testing]]
            [vis-everystate.core :as tla]
            [vis.extension :as ext]))

(defn- workspace [op payload]
  (is (= [:workspace-root nil] [op payload]))
  "/workspace")

(def ^:private cases
  [{:call #(tla/check "Counter.tla" {:workers 1 :diagram false})
    :tool "check" :options {:workers 1 :diagram false}
    :result {"status" "invariant" "story" ["1. Start: count = 0"]}}
   {:call #(tla/diagram "Counter.tla" {:max-nodes 5 :variables ["count"] :direction "TB"})
    :tool "diagram" :options {:max_nodes 5 :variables ["count"] :direction "TB"}
    :result {"states" 2 "edges" 2 "complete" true}}
   {:call #(tla/conform "Counter.tla" [{"state" {"with-hyphen" 0}}] {:hidden 2 :stutter true})
    :tool "conform" :options {:trace [{"state" {"with-hyphen" 0}}] :hidden 2 :stutter true}
    :result {"conforms" true "failed_line" nil}}
   {:call #(tla/pcal "Counter.tla" {:write false})
    :tool "pcal" :options {:write false}
    :result {"ok" true "path" "/workspace/Counter.tla" "messages" []}}])

(deftest dispatch-and-backend-errors
  (binding [ext/*host-call* workspace]
    (doseq [{:keys [call tool options result]} cases]
      (testing tool
        (with-redefs [tla/run-backend
                      (fn [request]
                        (is (= {:tool tool :workspace "/workspace" :spec "Counter.tla"
                                :options options}
                               request))
                        {:exit 0 :out (json/generate-string {:value result})})]
          (is (= result (call))))
        (with-redefs [tla/run-backend (constantly {:exit 0 :out (json/generate-string
                                                               {:error "Cannot read model."})})]
          (is (thrown-with-msg? clojure.lang.ExceptionInfo #"Cannot read model" (call))))))))

(deftest provisioning-error
  (binding [ext/*host-call* workspace]
    (with-redefs [tla/run-backend (constantly {:exit 1 :err "No matching wheel"})]
      (is (thrown-with-msg? clojure.lang.ExceptionInfo
                            #"Cannot provision or run the everystate backend. No matching wheel"
                            (tla/check "Counter.tla" {}))))))

(deftest no-workspace-no-backend
  (with-redefs [ext/workspace-root (constantly nil)
                tla/run-backend (fn [_] (is false "No backend without a session workspace."))]
    (is (thrown-with-msg? clojure.lang.ExceptionInfo #"workspace SDK" (tla/check "Counter.tla" {})))))

(defn -main [& _]
  (let [{:keys [fail error]} (run-tests 'vis-everystate.core-test)]
    (when (pos? (+ fail error)) (System/exit 1))))
