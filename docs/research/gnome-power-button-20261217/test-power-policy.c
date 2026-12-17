#include "tb371fc-power-policy.h"
static void test_board (void) {
  static const char yes[] = "lenovo,tb371fc\0qcom,sm8250";
  static const char no[] = "lenovo,tb371fc-extra\0qcom,sm8250";
  g_assert_true (tb371fc_dt_match (yes, sizeof yes));
  g_assert_false (tb371fc_dt_match (no, sizeof no));
  g_assert_false (tb371fc_dt_match (yes, strlen (yes)));
}
static void test_modes (void) {
  g_assert_true (tb371fc_mode_is_s2idle ("[s2idle] deep\n"));
  g_assert_false (tb371fc_mode_is_s2idle ("s2idle [deep]\n"));
  g_assert_false (tb371fc_mode_is_s2idle ("[s2idle]junk"));
}
static void test_proof (void) {
  const char *b = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee";
  const char *bad = "11111111-2222-3333-4444-555555555555";
  g_autofree char *s = g_strdup_printf ("tb371fc-gnome-s2idle-v1 %s\n", b);
  g_assert_true (tb371fc_proof_matches (s, strlen(s), b));
  g_assert_false (tb371fc_proof_matches (s, strlen(s), bad));
  g_assert_false (tb371fc_proof_matches (s, strlen(s)-1, b));
  g_assert_false (tb371fc_proof_matches (s, strlen(s)+1, b));
  g_assert_false (tb371fc_proof_matches ("", 0, b));
}
static void test_opt_in (void) {
  g_autoptr(GVariant) yes = g_variant_ref_sink (g_variant_new_string ("suspend"));
  g_autoptr(GVariant) nothing = g_variant_ref_sink (g_variant_new_string ("nothing"));
  g_autoptr(GVariant) mistyped = g_variant_ref_sink (g_variant_new_int32 (1));
  g_assert_true (tb371fc_user_selected_suspend (yes));
  g_assert_false (tb371fc_user_selected_suspend (NULL));
  g_assert_false (tb371fc_user_selected_suspend (nothing));
  g_assert_false (tb371fc_user_selected_suspend (mistyped));
}
int main (int argc, char **argv) {
  g_test_init (&argc, &argv, NULL);
  g_test_add_func ("/policy/compatible", test_board);
  g_test_add_func ("/policy/selected-s2idle", test_modes);
  g_test_add_func ("/policy/same-boot-proof", test_proof);
  g_test_add_func ("/policy/explicit-user-opt-in", test_opt_in);
  return g_test_run();
}
