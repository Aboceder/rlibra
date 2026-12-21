/// <reference types="@raycast/api">

/* 🚧 🚧 🚧
 * This file is auto-generated from the extension's manifest.
 * Do not modify manually. Instead, update the `package.json` file.
 * 🚧 🚧 🚧 */

/* eslint-disable @typescript-eslint/ban-types */

type ExtensionPreferences = {}

/** Preferences accessible in all the extension's commands */
declare type Preferences = ExtensionPreferences

declare namespace Preferences {
  /** Preferences accessible in the `browse-posts` command */
  export type BrowsePosts = ExtensionPreferences & {}
  /** Preferences accessible in the `notifications` command */
  export type Notifications = ExtensionPreferences & {}
}

declare namespace Preferences {
  namespace Widgets {
    export type UnreadNotifications = ExtensionPreferences & {}
  }
}

declare namespace Arguments {
  /** Arguments passed to the `browse-posts` command */
  export type BrowsePosts = {}
  /** Arguments passed to the `notifications` command */
  export type Notifications = {}
}

