import type { Locator } from '@playwright/test';
import { BasePage } from './base.page';

export class MyProfilePage extends BasePage {
  readonly path = "/~/+/";

  /** My Profile */
  get my_profile_heading(): Locator {
    return this.locator("my_profile.my_profile_heading");
  }

  /** Display name */
  get display_name_textbox(): Locator {
    return this.locator("my_profile.display_name_textbox");
  }

  /** Email */
  get email_textbox(): Locator {
    return this.locator("my_profile.email_textbox");
  }

  /** Export selected conversation as Markdown */
  get export_selected_conversation_as_markdown_button(): Locator {
    return this.locator("my_profile.export_selected_conversation_as_markdown_button");
  }

  /** Collapse sidebar */
  get collapse_sidebar_button(): Locator {
    return this.locator("my_profile.collapse_sidebar_button");
  }

  /** Chat */
  get chat_radio(): Locator {
    return this.locator("my_profile.chat_radio");
  }

  /** My Profile */
  get my_profile_radio(): Locator {
    return this.locator("my_profile.my_profile_radio");
  }

  /** Settings */
  get settings_radio(): Locator {
    return this.locator("my_profile.settings_radio");
  }

  /** New chat */
  get new_chat_button(): Locator {
    return this.locator("my_profile.new_chat_button");
  }

  /** opens manage current chat from profile */
  get manage_current_chat_button(): Locator {
    return this.locator("my_profile.manage_current_chat_button");
  }

  /** Delete this chat */
  get delete_this_chat_button(): Locator {
    return this.locator("my_profile.delete_this_chat_button");
  }

  /** Save title */
  get save_title_button(): Locator {
    return this.locator("my_profile.save_title_button");
  }

  /** Conversation title */
  get conversation_title_textbox(): Locator {
    return this.locator("my_profile.conversation_title_textbox");
  }

  /** Hey, how ve you doing? */
  get hey_how_ve_you_doing_button(): Locator {
    return this.locator("my_profile.hey_how_ve_you_doing_button");
  }

  /** Log out */
  get log_out_button(): Locator {
    return this.locator("my_profile.log_out_button");
  }

  /** Account */
  get account_radiogroup(): Locator {
    return this.locator("my_profile.account_radiogroup");
  }
}
