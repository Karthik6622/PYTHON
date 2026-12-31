import type { Locator } from '@playwright/test';
import { BasePage } from './base.page';

export class CreateAccountPage extends BasePage {
  readonly path = "/~/+/";

  /** Create your account */
  get create_your_account_heading(): Locator {
    return this.locator("create_account.create_your_account_heading");
  }

  /** Display name */
  get display_name_textbox(): Locator {
    return this.locator("create_account.display_name_textbox");
  }

  /** Email */
  get email_textbox(): Locator {
    return this.locator("create_account.email_textbox");
  }

  /** Help for Password */
  get help_for_password_button(): Locator {
    return this.locator("create_account.help_for_password_button");
  }

  /** Password */
  get password_textbox(): Locator {
    return this.locator("create_account.password_textbox");
  }

  /** toggles password visibility */
  get show_password_button(): Locator {
    return this.locator("create_account.show_password_button");
  }

  /** Confirm password */
  get confirm_password_textbox(): Locator {
    return this.locator("create_account.confirm_password_textbox");
  }

  /** toggles password visibility (second instance) */
  get show_password_button_2(): Locator {
    return this.locator("create_account.show_password_button_2");
  }

  /** I have read the privacy notice and understand this is an AI */
  get i_have_read_the_privacy_notice_and_under_checkbox(): Locator {
    return this.locator("create_account.i_have_read_the_privacy_notice_and_under_checkbox");
  }

  /** Log in */
  get log_in_button(): Locator {
    return this.locator("create_account.log_in_button");
  }

  /** returns to welcome screen */
  get back_to_welcome_button(): Locator {
    return this.locator("create_account.back_to_welcome_button");
  }

  /** presents continue-with-options on create account */
  get or_continue_with_div(): Locator {
    return this.locator("create_account.or_continue_with_div");
  }

  /** Continue with Google */
  get continue_with_google_button(): Locator {
    return this.locator("create_account.continue_with_google_button");
  }

  /** Continue with GitHub */
  get continue_with_github_link(): Locator {
    return this.locator("create_account.continue_with_github_link");
  }

  /** prompts existing users to log in */
  get already_have_an_account_div(): Locator {
    return this.locator("create_account.already_have_an_account_div");
  }
}
